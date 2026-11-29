# 两篇正式训练综述及原始证据

保留最终提交的英文正文。引文取正文实际标记，逐篇关联同一任务的原始摘要；产物按调度步保存，含返工版本。

## episode-0059 · Experience retrieval

Task `e2b7b432107717b42395`，review v1，1457 词。工作流 167,958 Token，评审 49,077 Token。终止原因 `completed`。

### Original instruction

Write a literature review in English on Experience retrieval within Agent memory. Cover papers first submitted from 2022 through 2025. Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply. Address the following questions. How do agents select past experiences that apply to the current situation? What conclusions can be drawn by combining the available methods and evaluation evidence, and under what conditions do those conclusions hold? Organize the review into an overview of method families, an evidence matrix, and a discussion of limitations and open questions. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.

### Final review

# Selecting the Right Past: Experience Retrieval in Agent Memory (2022–2025)

## 1. Scope and framing

This review synthesises ten papers on how LLM agents select past experience that applies to a new situation. All ten were first submitted in 2025, between January and December; although the review window is 2022–2025, the supplied evidence contains nothing from 2022–2024, so no historical claim about the origin of these designs can be supported here. The papers also disagree about what an experience is: a stored trajectory [arXiv:2505.16067], synthesised environment dynamics [arXiv:2506.06698], a repair strategy [arXiv:2507.23361], a tool-capability profile [arXiv:2510.06664], a rule distilled from human feedback [arXiv:2511.10674], a page snapshot [arXiv:2507.21953], or a (state, task, plan, outcome) tuple [arXiv:2501.19318]. Two sit at the boundary: Zep [arXiv:2501.13956] retrieves facts and temporal relations rather than procedural experience, and MemEvolve [arXiv:2512.18746] evolves the retrieval architecture rather than retrieving items. Reported findings are attributed to their authors; the cross-paper synthesis is mine.

## 2. Method families

### 2.1 Similarity retrieval over episodic traces

The most common design stores interaction records and retrieves them by similarity to the current task or state. MINDSTORES [arXiv:2501.19318] embeds (state, task, plan, outcome) tuples as natural language and retrieves them to prompt a planner in Minecraft; the authors state that these experiences "can then be efficiently retrieved," but the abstract names no similarity metric, threshold, or index. MapAgent [arXiv:2507.21953] narrows the unit to a page snapshot capturing UI layout and functional context, and its coarse-to-fine planner "retrieves relevant pages from the memory database based on similarity"; the metric is again unspecified. Both papers establish the pattern—embed, match, inject—without exposing the rule that decides which record wins.

### 2.2 Distilled abstractions instead of raw traces

A second family compresses experience before storage, changing what retrieval must match. SWE-Exp [arXiv:2507.23361] builds a "multi-faceted experience bank" covering successful and failed repairs and extracts knowledge at levels from problem comprehension to specific code changes. CER [arXiv:2506.06698] accumulates and synthesises past trajectories into a dynamic buffer holding environment dynamics and decision patterns. In text-to-SQL, a learning agent distils knowledge revealed by natural-language feedback into structured memory [arXiv:2511.10674]. Because these stores hold generalised patterns rather than single episodes, selection resembles choosing a strategy more than replaying a trajectory; none of the three abstracts reports the matching function or how many entries are retrieved.

### 2.3 Capability and procedural memory

ToolMem [arXiv:2510.06664] stores summarised strengths and weaknesses of tools and, at inference, retrieves relevant entries to select a tool. SMITH [arXiv:2512.11303] separates procedural, semantic, and episodic memory, retrieves episodic entries by semantic similarity, and creates new tools through iterative code generation in sandboxes. The retrieval target here is not a past solution but a prediction about a resource's behaviour, making selection a ranking over capabilities rather than over situations.

### 2.4 Temporal and graph-structured memory

Zep [arXiv:2501.13956], through its Graphiti engine, synthesises unstructured conversational and structured business data into a temporally aware knowledge graph that preserves historical relationships. Selection must therefore respect time and entity links, not only surface similarity. The abstract reports benchmark gains but not the graph schema or traversal procedure, so the retrieval mechanism cannot be reconstructed from it.

### 2.5 Evolving the retrieval policy itself

MemEvolve [arXiv:2512.18746] jointly meta-evolves experiential knowledge and memory architecture, with EvolveLab distilling twelve memory systems into an encode–store–retrieve–manage design space. It is the only paper here that treats the retrieval architecture as an object of optimisation; the authors report gains up to 17.06% but do not separate them from the EvolveLab implementation substrate.

## 3. Evidence matrix

| Paper | Selection signal | Evaluation | Reported outcome | Not reported |
|---|---|---|---|---|
| MINDSTORES [arXiv:2501.19318] | embedding similarity over (state, task, plan, outcome) | MineDojo | better than memory-based LLM planners | metrics, baseline detail |
| MapAgent [arXiv:2507.21953] | page similarity, coarse-to-fine | real-world mobile tasks | "superior" to existing methods | numbers, similarity metric |
| CER [arXiv:2506.06698] | retrieval from synthesised buffer | WebArena, VisualWebArena | 36.7% / 31.9% success | scoring rule, ablations |
| SWE-Exp [arXiv:2507.23361] | multi-level experience bank | SWE-Bench Verified | 73.0% Pass@1 (Claude 4 Sonnet) | ranking, bank size |
| Text-to-SQL [arXiv:2511.10674] | structured memory of distilled feedback | BIRD Dev | accuracy gains, error reduction | percentages, memory structure |
| ToolMem [arXiv:2510.06664] | tool-capability entries | text and text-to-image generation | +14.8/+28.7% prediction; +21/+24 points selection | retrieval rule |
| SMITH [arXiv:2512.11303] | episodic semantic similarity plus procedural/semantic stores | GAIA | 81.8% Pass@1 | thresholds, ablations |
| Zep [arXiv:2501.13956] | temporal knowledge graph | DMR, LongMemEval | 94.8% vs 93.4%; +18.5% accuracy, −90% latency | schema, baseline configuration |
| MemEvolve [arXiv:2512.18746] | evolved encode/store/retrieve/manage architecture | four agentic benchmarks | up to +17.06% | benchmark names, search cost |
| Memory management [arXiv:2505.16067] | similarity-driven replay plus quality labels | controlled experiments | experience-following; error propagation | datasets, effect sizes |

## 4. How agents select applicable experience

Across the set, selection operates at four levels. First, pure similarity over stored states is the default gate: MINDSTORES, MapAgent, and CER all retrieve by resemblance between the current situation and stored records [arXiv:2501.19318][arXiv:2507.21953][arXiv:2506.06698]. Second, structure is imposed on the store rather than on the matcher: SMITH routes among procedural, semantic, and episodic components [arXiv:2512.11303], and SWE-Exp indexes experience at multiple abstraction levels [arXiv:2507.23361]. Third, some systems select by resource identity rather than situational resemblance, retrieving tool profiles [arXiv:2510.06664] or domain rules distilled from feedback [arXiv:2511.10674]. Fourth, Zep constrains selection by temporal and relational validity [arXiv:2501.13956]. MemEvolve is the only case where the selection policy itself is searched rather than hand-designed [arXiv:2512.18746].

My synthesis is that the field converges on embedding similarity as a first-stage filter and compensates for its bluntness with curation and structure. No abstract in this set reports a calibrated threshold, a learned re-ranker, or a re-ranking stage after retrieval. Selection is also not neutral: the memory-management study reports an experience-following property whereby high input similarity between a task and a retrieved record often yields highly similar agent outputs, so a poor record can propagate error into later tasks [arXiv:2505.16067]. That finding reframes retrieval as a quality-control problem as much as a matching problem.

## 5. Combined conclusions and their conditions

Three conclusions are supported when the papers are read together. (1) Reusing curated experience improves downstream success on benchmarks with recurring structure: 36.7% average on WebArena, a 51.0% relative gain over the GPT-4o baseline, and 31.9% on VisualWebArena [arXiv:2506.06698]; 73.0% Pass@1 on SWE-Bench Verified [arXiv:2507.23361]; 81.8% Pass@1 on GAIA against Alita at 75.2% and Memento at 70.9% [arXiv:2512.11303]; 94.8% versus 93.4% on DMR and up to 18.5% accuracy with 90% lower latency on LongMemEval [arXiv:2501.13956]; and 21 and 24 absolute-point gains in tool selection [arXiv:2510.06664]. (2) Abstraction appears to matter more than raw storage volume, since the strongest reported numbers come from systems that distil before storing [arXiv:2507.23361][arXiv:2506.06698][arXiv:2511.10674]. This is cross-paper inference, not a controlled comparison: backbones, benchmarks, and baselines all differ. (3) Quality regulation is a precondition rather than an optional extra, because inaccurate past experiences compound while some correct executions are misleading, and future task evaluations can serve as free quality labels [arXiv:2505.16067].

These conclusions hold under identifiable conditions: the task distribution must contain recurring structure that makes an analogous past case informative; stored experience must be curated or filtered; the retrieval unit must match the granularity of the decision, whether page, tuple, strategy, or tool profile; and success must be measured by downstream task outcome. They weaken where conditions are absent. Several results rest on a single benchmark with a single backbone—GAIA [arXiv:2512.11303], SWE-Bench Verified with Claude 4 Sonnet [arXiv:2507.23361], and mobile automation in unspecified real-world settings [arXiv:2507.21953]—so generality is asserted rather than demonstrated. Only MemEvolve reports transfer across benchmarks and backbone models [arXiv:2512.18746], and only the memory-management study examines the failure mode of a bad retrieval [arXiv:2505.16067].

## 6. Limitations and open questions

This review rests on abstracts alone, and that bounds every claim. Eight of the ten abstracts omit the retrieval scoring rule, threshold, or index size, so no paper here can be replicated from its abstract. Three report no quantitative results at all, only "significantly better" or "superior" [arXiv:2501.19318][arXiv:2507.21953][arXiv:2511.10674]. No shared benchmark or baseline links the papers: comparators are named only against Alita and Memento [arXiv:2512.11303], MemGPT [arXiv:2501.13956], and a GPT-4o agent baseline [arXiv:2506.06698]. Ablations isolating retrieval from generation, tool creation, or curriculum are not reported [arXiv:2506.06698][arXiv:2507.23361][arXiv:2512.11303]. Cost and latency appear only in Zep [arXiv:2501.13956], and MemEvolve does not report search cost [arXiv:2512.18746]. Finally, benchmark success does not establish that the retrieved experience was the right one; that construct-validity question remains open, as does negative transfer in the absence of curated quality signals.

## 7. Conclusion

Experience retrieval in agent memory is converging on a two-part recipe: a similarity-based first pass over a store that is deliberately structured and distilled, plus a curation stage that decides what deserves to be retrievable. The reported gains are substantial but heterogeneous, obtained on different benchmarks with different backbones and rarely dissected by ablation. The most defensible combined claim is conditional: retrieval of curated, appropriately abstracted experience improves agent performance when tasks recur and when memory quality is actively regulated, and the evidence does not yet show that any specific matching function is responsible for the gains.

### 正文引文及对应的原始摘要


**2505.16067 · How Memory Management Impacts LLM Agents: An Empirical Study of Experience-Following Behavior**

Memory is a critical component in large language model (LLM)-based agents, enabling them to store and retrieve past executions to improve task performance over time. In this paper, we conduct an empirical study on how memory management choices impact the LLM agents' behavior, especially their long-term performance. Specifically, we focus on two fundamental memory management operations that are widely used by many agent frameworks-memory addition and deletion-to systematically study their impact on the agent behavior. Through our quantitative analysis, we find that LLM agents display an experience-following property: high similarity between a task input and the input in a retrieved memory record often results in highly similar agent outputs. Our analysis further reveals two significant challenges associated with this property: error propagation, where inaccuracies in past experiences compound and degrade future performance, and misaligned experience replay, where some seemingly correct executions can provide limited or even misleading value as experiences. Through controlled experiments, we demonstrate the importance of regulating experience quality within the memory bank and show that future task evaluations can serve as free quality labels for stored memory. Our findings offer insights into the behavioral dynamics of LLM agent memory systems and provide practical guidance for designing memory components that support robust, long-term agent performance.


**2506.06698 · Contextual Experience Replay for Self-Improvement of Language Agents**

Large language model (LLM) agents have been applied to sequential decision-making tasks such as web navigation, but without any environment-specific experiences, they often fail in these complex tasks. Moreover, current LLM agents are not designed to continually learn from past experiences during inference time, which could be crucial for them to gain these environment-specific experiences. To address this, we propose Contextual Experience Replay (CER), a training-free framework to enable efficient self-improvement for language agents in their context window. Specifically, CER accumulates and synthesizes past experiences into a dynamic memory buffer. These experiences encompass environment dynamics and common decision-making patterns, allowing the agents to retrieve and augment themselves with relevant knowledge in new tasks, enhancing their adaptability in complex environments. We evaluate CER on the challenging WebArena and VisualWebArena benchmarks. On VisualWebArena, CER achieves a competitive performance of 31.9%. On WebArena, CER also gets a competitive average success rate of 36.7%, relatively improving the success rate of the GPT-4o agent baseline by 51.0%. We also conduct a comprehensive analysis on it to prove its efficiency, validity and understand it better.


**2507.23361 · SWE-Exp: Experience-Driven Software Issue Resolution**

Recent advances in large language model (LLM) agents have shown remarkable progress in software issue resolution, leveraging advanced techniques such as multi-agent collaboration and Monte Carlo Tree Search (MCTS). However, current agents act as memoryless explorers - treating each problem separately without retaining or reusing knowledge from previous repair experiences. This leads to redundant exploration of failed trajectories and missed chances to adapt successful issue resolution methods to similar problems. To address this problem, we introduce SWE-Exp, an experience-enhanced approach that distills concise and actionable experience from prior agent trajectories, enabling continuous learning across issues. Our method introduces a multi-faceted experience bank that captures both successful and failed repair attempts. Specifically, it extracts reusable issue resolution knowledge at different levels - from high-level problem comprehension to specific code changes. Experiments show that SWE-Exp achieves a Pass@1 resolution rate of 73.0% on SWE-Bench Verified using the state-of-the-art LLM Claude 4 Sonnet, significantly outperforming prior results under other agent frameworks. Our approach establishes a new paradigm in which automated software engineering agents systematically accumulate and leverage repair expertise, fundamentally shifting from trial-and-error exploration to strategic, experience-driven issue resolution.


**2510.06664 · ToolMem: Enhancing Multimodal Agents with Learnable Tool Capability Memory**

Agents utilizing tools powered by large language models (LLMs) or vision-language models (VLMs) have demonstrated remarkable progress in diverse tasks across text and visual modalities. Unlike traditional tools such as calculators, which give deterministic outputs, neural tools perform uncertainly across task scenarios. While different tools for a task may excel in varied scenarios, existing agents typically rely on fixed tools, thus limiting the flexibility in selecting the most suitable tool for specific tasks. In contrast, humans snowball their understanding of the capabilities of different tools by interacting with them, and apply this knowledge to select the optimal tool when solving a future task. To build agents that similarly benefit from this process, we propose ToolMem that enables agents to develop memories of tool capabilities from previous interactions, by summarizing their strengths and weaknesses and storing them in memory; at inference, the agent can retrieve relevant entries from ToolMem, and select the best tool to solve individual tasks more accurately. We evaluate ToolMem on learning varied text generation and text-to-image generation neural tools. Compared to no-memory, generic agents, we find ToolMem-augmented agents predict tool performance 14.8% and 28.7% more accurately across text and multimodal generation scenarios. Moreover, ToolMem facilitates optimal tool selection among multiple choices by 21% and 24% absolute increases in respective scenarios.


**2511.10674 · Continual Learning of Domain Knowledge from Human Feedback in Text-to-SQL**

Large Language Models (LLMs) can generate SQL queries from natural language questions but struggle with database-specific schemas and tacit domain knowledge. We introduce a framework for continual learning from human feedback in text-to-SQL, where a learning agent receives natural language feedback to refine queries and distills the revealed knowledge for reuse on future tasks. This distilled knowledge is stored in a structured memory, enabling the agent to improve execution accuracy over time. We design and evaluate multiple variations of a learning agent architecture that vary in how they capture and retrieve past experiences. Experiments on the BIRD benchmark Dev set show that memory-augmented agents, particularly the Procedural Agent, achieve significant accuracy gains and error reduction by leveraging human-in-the-loop feedback. Our results highlight the importance of transforming tacit human expertise into reusable knowledge, paving the way for more adaptive, domain-aware text-to-SQL systems that continually learn from a human-in-the-loop.


**2507.21953 · MapAgent: Trajectory-Constructed Memory-Augmented Planning for Mobile Task Automation**

The recent advancement of autonomous agents powered by Large Language Models (LLMs) has demonstrated significant potential for automating tasks on mobile devices through graphical user interfaces (GUIs). Despite initial progress, these agents still face challenges when handling complex real-world tasks. These challenges arise from a lack of knowledge about real-life mobile applications in LLM-based agents, which may lead to ineffective task planning and even cause hallucinations. To address these challenges, we propose a novel LLM-based agent framework called MapAgent that leverages memory constructed from historical trajectories to augment current task planning. Specifically, we first propose a trajectory-based memory mechanism that transforms task execution trajectories into a reusable and structured page-memory database. Each page within a trajectory is extracted as a compact yet comprehensive snapshot, capturing both its UI layout and functional context. Secondly, we introduce a coarse-to-fine task planning approach that retrieves relevant pages from the memory database based on similarity and injects them into the LLM planner to compensate for potential deficiencies in understanding real-world app scenarios, thereby achieving more informed and context-aware task planning. Finally, planned tasks are transformed into executable actions through a task executor supported by a dual-LLM architecture, ensuring effective tracking of task progress. Experimental results in real-world scenarios demonstrate that MapAgent achieves superior performance to existing methods. The code will be open-sourced to support further research.


**2501.19318 · MINDSTORES: Memory-Informed Neural Decision Synthesis for Task-Oriented Reinforcement in Embodied Systems**

While large language models (LLMs) have shown promising capabilities as zero-shot planners for embodied agents, their inability to learn from experience and build persistent mental models limits their robustness in complex open-world environments like Minecraft. We introduce MINDSTORES, an experience-augmented planning framework that enables embodied agents to build and leverage mental models through natural interaction with their environment. Drawing inspiration from how humans construct and refine cognitive mental models, our approach extends existing zero-shot LLM planning by maintaining a database of past experiences that informs future planning iterations. The key innovation is representing accumulated experiences as natural language embeddings of (state, task, plan, outcome) tuples, which can then be efficiently retrieved and reasoned over by an LLM planner to generate insights and guide plan refinement for novel states and tasks. Through extensive experiments in the MineDojo environment, a simulation environment for agents in Minecraft that provides low-level controls for Minecraft, we find that MINDSTORES learns and applies its knowledge significantly better than existing memory-based LLM planners while maintaining the flexibility and generalization benefits of zero-shot approaches, representing an important step toward more capable embodied AI systems that can learn continuously through natural experience.


**2501.13956 · Zep: A Temporal Knowledge Graph Architecture for Agent Memory**

We introduce Zep, a novel memory layer service for AI agents that outperforms the current state-of-the-art system, MemGPT, in the Deep Memory Retrieval (DMR) benchmark. Additionally, Zep excels in more comprehensive and challenging evaluations than DMR that better reflect real-world enterprise use cases. While existing retrieval-augmented generation (RAG) frameworks for large language model (LLM)-based agents are limited to static document retrieval, enterprise applications demand dynamic knowledge integration from diverse sources including ongoing conversations and business data. Zep addresses this fundamental limitation through its core component Graphiti -- a temporally-aware knowledge graph engine that dynamically synthesizes both unstructured conversational data and structured business data while maintaining historical relationships. In the DMR benchmark, which the MemGPT team established as their primary evaluation metric, Zep demonstrates superior performance (94.8% vs 93.4%). Beyond DMR, Zep's capabilities are further validated through the more challenging LongMemEval benchmark, which better reflects enterprise use cases through complex temporal reasoning tasks. In this evaluation, Zep achieves substantial results with accuracy improvements of up to 18.5% while simultaneously reducing response latency by 90% compared to baseline implementations. These results are particularly pronounced in enterprise-critical tasks such as cross-session information synthesis and long-term context maintenance, demonstrating Zep's effectiveness for deployment in real-world applications.


**2512.18746 · MemEvolve: Meta-Evolution of Agent Memory Systems**

Self-evolving memory systems are unprecedentedly reshaping the evolutionary paradigm of large language model (LLM)-based agents. Prior work has predominantly relied on manually engineered memory architectures to store trajectories, distill experience, and synthesize reusable tools, enabling agents to evolve on the fly within environment interactions. However, this paradigm is fundamentally constrained by the staticity of the memory system itself: while memory facilitates agent-level evolving, the underlying memory architecture cannot be meta-adapted to diverse task contexts. To address this gap, we propose MemEvolve, a meta-evolutionary framework that jointly evolves agents' experiential knowledge and their memory architecture, allowing agent systems not only to accumulate experience but also to progressively refine how they learn from it. To ground MemEvolve in prior research and foster openness in future self-evolving systems, we introduce EvolveLab, a unified self-evolving memory codebase that distills twelve representative memory systems into a modular design space (encode, store, retrieve, manage), providing both a standardized implementation substrate and a fair experimental arena. Extensive evaluations on four challenging agentic benchmarks demonstrate that MemEvolve achieves (I) substantial performance gains, improving frameworks such as SmolAgent and Flash-Searcher by up to $17.06\%$; and (II) strong cross-task and cross-LLM generalization, designing memory architectures that transfer effectively across diverse benchmarks and backbone models.


**2512.11303 · Unifying Dynamic Tool Creation and Cross-Task Experience Sharing through Cognitive Memory Architecture**

Large Language Model agents face fundamental challenges in adapting to novel tasks due to limitations in tool availability and experience reuse. Existing approaches either rely on predefined tools with limited coverage or build tools from scratch without leveraging past experiences, leading to inefficient exploration and suboptimal performance. We introduce SMITH (Shared Memory Integrated Tool Hub), a unified cognitive architecture that seamlessly integrates dynamic tool creation with cross-task experience sharing through hierarchical memory organization. SMITH organizes agent memory into procedural, semantic, and episodic components, enabling systematic capability expansion while preserving successful execution patterns. Our approach formalizes tool creation as iterative code generation within controlled sandbox environments and experience sharing through episodic memory retrieval with semantic similarity matching. We further propose a curriculum learning strategy based on agent-ensemble difficulty re-estimation. Extensive experiments on the GAIA benchmark demonstrate SMITH's effectiveness, achieving 81.8% Pass@1 accuracy and outperforming state-of-the-art baselines including Alita (75.2%) and Memento (70.9%). Our work establishes a foundation for building truly adaptive agents that continuously evolve their capabilities through principled integration of tool creation and experience accumulation.


未在候选池找到的引文 ID：set()

### Summary / Verification artifacts



```json
[
  {
    "step": 2,
    "agent": "summary.weak",
    "targets": [
      "2505.16067",
      "2506.06698",
      "2507.23361",
      "2512.18746",
      "2512.11303"
    ],
    "valid": false,
    "output": null,
    "error": "Agent exhausted its request limit without a valid artifact"
  },
  {
    "step": 3,
    "agent": "summary.strong",
    "targets": [
      "2505.16067",
      "2506.06698",
      "2507.23361",
      "2512.18746",
      "2512.11303"
    ],
    "valid": true,
    "output": {
      "summaries": [
        {
          "paper_id": "2505.16067",
          "research_problem": "How do memory management choices, especially memory addition and deletion, affect LLM-agent behavior and long-term performance, including the retrieval and reuse of past executions?",
          "core_method": "An empirical study combining quantitative analysis with controlled experiments on memory addition and deletion in LLM-agent memory systems.",
          "mechanism": "The study analyzes similarity between a current task input and inputs in retrieved memory records, then examines how retrieved experiences shape agent outputs and how errors or misleading experiences propagate through memory. It tests whether regulating experience quality in the memory bank improves behavior and whether future task evaluations can label stored memory quality.",
          "contributions": [
            "Characterizes an experience-following property in LLM agents: similar task inputs and retrieved memory inputs tend to yield similar agent outputs.",
            "Identifies error propagation and misaligned experience replay as challenges associated with experience following.",
            "Shows through controlled experiments that regulating experience quality matters and that future task evaluations can serve as free quality labels for stored memory."
          ],
          "reported_results": [
            "LLM agents display experience-following behavior: high input similarity between a task and a retrieved memory record often produces highly similar outputs.",
            "Inaccuracies in past experiences can compound and degrade future performance, while some seemingly correct executions provide limited or misleading value as experiences.",
            "Controlled experiments support regulating experience quality within the memory bank and using future task evaluations as quality labels."
          ],
          "limitations": [
            "No explicit limitations are stated in the abstract.",
            "The abstract does not report the specific datasets, agent frameworks, sample sizes, quantitative metrics, or effect sizes used in the controlled experiments.",
            "It does not specify the conditions under which future task evaluations are valid quality labels."
          ],
          "claims": [
            {
              "claim_id": "2505.16067-C1",
              "paper_id": "2505.16067",
              "claim_type": "reported_finding",
              "claim": "Agents tend to produce outputs highly similar to retrieved memories when current and stored task inputs are highly similar.",
              "evidence_quote": "LLM agents display an experience-following property: high similarity between a task input and the input in a retrieved memory record often results in highly similar agent outputs."
            },
            {
              "claim_id": "2505.16067-C2",
              "paper_id": "2505.16067",
              "claim_type": "reported_finding",
              "claim": "Downstream task evaluations can act as free labels for the quality of stored memory.",
              "evidence_quote": "future task evaluations can serve as free quality labels for stored memory."
            }
          ]
        },
        {
          "paper_id": "2506.06698",
          "research_problem": "LLM agents often fail complex sequential decision-making tasks such as web navigation without environment-specific experience, and they are not designed to continually learn from past experiences during inference.",
          "core_method": "Contextual Experience Replay (CER), a training-free framework for efficient self-improvement of language agents within their context window.",
          "mechanism": "CER accumulates and synthesizes past experiences into a dynamic memory buffer. The buffer contains environment dynamics and common decision-making patterns; agents retrieve relevant knowledge for new tasks and augment their context with it.",
          "contributions": [
            "Proposes a training-free self-improvement framework that lets language agents learn from past experiences at inference time.",
            "Introduces a dynamic memory buffer that stores synthesized environment dynamics and decision patterns for retrieval in new tasks.",
            "Evaluates CER on WebArena and VisualWebArena and reports competitive performance plus an analysis of efficiency and validity."
          ],
          "reported_results": [
            "CER achieves 31.9% on VisualWebArena.",
            "CER achieves a 36.7% average success rate on WebArena, a 51.0% relative improvement over the GPT-4o agent baseline.",
            "The authors report a comprehensive analysis supporting CER's efficiency and validity."
          ],
          "limitations": [
            "No explicit limitations are stated in the abstract.",
            "The abstract does not report the memory capacity, retrieval scoring rule, or ablation results needed to isolate which component drives gains.",
            "It reports results only for WebArena and VisualWebArena; applicability beyond these benchmarks is not established in the abstract."
          ],
          "claims": [
            {
              "claim_id": "2506.06698-C1",
              "paper_id": "2506.06698",
              "claim_type": "method",
              "claim": "CER builds a dynamic memory buffer by accumulating and synthesizing past experiences.",
              "evidence_quote": "CER accumulates and synthesizes past experiences into a dynamic memory buffer."
            },
            {
              "claim_id": "2506.06698-C2",
              "paper_id": "2506.06698",
              "claim_type": "reported_result",
              "claim": "On WebArena, CER reaches a 36.7% average success rate and improves the GPT-4o agent baseline by 51.0% relative.",
              "evidence_quote": "On WebArena, CER also gets a competitive average success rate of 36.7%, relatively improving the success rate of the GPT-4o agent baseline by 51.0%."
            }
          ]
        },
        {
          "paper_id": "2507.23361",
          "research_problem": "Software issue-resolution agents act as memoryless explorers, treating each problem separately and failing to retain or reuse repair knowledge, which causes redundant exploration and missed adaptation of successful methods.",
          "core_method": "SWE-Exp, an experience-enhanced approach that distills concise, actionable experience from prior agent trajectories to support continuous learning across issues.",
          "mechanism": "SWE-Exp uses a multi-faceted experience bank that captures both successful and failed repair attempts. It extracts reusable issue-resolution knowledge at levels ranging from high-level problem comprehension to specific code changes.",
          "contributions": [
            "Introduces an experience-enhanced software issue-resolution approach that learns across issues rather than resetting for each problem.",
            "Builds a multi-faceted experience bank covering successful and failed repair attempts and multiple levels of reusable knowledge.",
            "Reports a new state-of-the-art Pass@1 result on SWE-Bench Verified and frames repair as strategic, experience-driven resolution."
          ],
          "reported_results": [
            "SWE-Exp achieves a 73.0% Pass@1 resolution rate on SWE-Bench Verified using Claude 4 Sonnet.",
            "The authors report that this significantly outperforms prior results under other agent frameworks.",
            "The approach is presented as shifting software agents from trial-and-error exploration to accumulating and leveraging repair expertise."
          ],
          "limitations": [
            "No explicit limitations are stated in the abstract.",
            "The abstract does not report how experiences are retrieved or ranked for a new issue, the size or curation of the experience bank, or ablation results.",
            "It reports a single benchmark result with Claude 4 Sonnet and does not give cost, latency, or failure-case analysis."
          ],
          "claims": [
            {
              "claim_id": "2507.23361-C1",
              "paper_id": "2507.23361",
              "claim_type": "method",
              "claim": "SWE-Exp maintains an experience bank containing both successful and failed repair attempts.",
              "evidence_quote": "Our method introduces a multi-faceted experience bank that captures both successful and failed repair attempts."
            },
            {
              "claim_id": "2507.23361-C2",
              "paper_id": "2507.23361",
              "claim_type": "reported_result",
              "claim": "SWE-Exp reaches a 73.0% Pass@1 resolution rate on SWE-Bench Verified with Claude 4 Sonnet.",
              "evidence_quote": "Experiments show that SWE-Exp achieves a Pass@1 resolution rate of 73.0% on SWE-Bench Verified using the state-of-the-art LLM Claude 4 Sonnet, significantly outperforming prior results under other agent frameworks."
            }
          ]
        },
        {
          "paper_id": "2512.18746",
          "research_problem": "Self-evolving agent memory systems rely on manually engineered, static memory architectures that cannot be meta-adapted to diverse task contexts, even though memory supports agent-level evolution.",
          "core_method": "MemEvolve, a meta-evolutionary framework that jointly evolves agents' experiential knowledge and their memory architecture, plus EvolveLab, a unified self-evolving memory codebase.",
          "mechanism": "MemEvolve refines both what agents remember and how they learn from it. EvolveLab distills twelve representative memory systems into a modular design space covering encode, store, retrieve, and manage, providing a standardized implementation and experimental arena.",
          "contributions": [
            "Proposes joint meta-evolution of experiential knowledge and memory architecture rather than only agent-level adaptation.",
            "Introduces EvolveLab as a unified codebase and modular design space for self-evolving memory systems.",
            "Reports performance gains and cross-task, cross-LLM generalization across four agentic benchmarks."
          ],
          "reported_results": [
            "MemEvolve improves frameworks such as SmolAgent and Flash-Searcher by up to 17.06%.",
            "Evaluations on four challenging agentic benchmarks show substantial performance gains.",
            "The designed memory architectures transfer across diverse benchmarks and backbone models."
          ],
          "limitations": [
            "No explicit limitations are stated in the abstract.",
            "The abstract does not name the four benchmarks, detail the meta-evolution procedure, or separate gains from the EvolveLab implementation substrate.",
            "It does not report search cost, compute requirements, or variance across runs."
          ],
          "claims": [
            {
              "claim_id": "2512.18746-C1",
              "paper_id": "2512.18746",
              "claim_type": "method",
              "claim": "MemEvolve jointly evolves agents' experiential knowledge and their memory architecture.",
              "evidence_quote": "we propose MemEvolve, a meta-evolutionary framework that jointly evolves agents' experiential knowledge and their memory architecture, allowing agent systems not only to accumulate experience but also to progressively refine how they learn from it."
            },
            {
              "claim_id": "2512.18746-C2",
              "paper_id": "2512.18746",
              "claim_type": "contribution",
              "claim": "EvolveLab distills twelve representative memory systems into a modular encode-store-retrieve-manage design space.",
              "evidence_quote": "we introduce EvolveLab, a unified self-evolving memory codebase that distills twelve representative memory systems into a modular design space (encode, store, retrieve, manage)"
            }
          ]
        },
        {
          "paper_id": "2512.11303",
          "research_problem": "LLM agents struggle to adapt to novel tasks because predefined tools have limited coverage and building tools from scratch fails to reuse past experience, causing inefficient exploration and suboptimal performance.",
          "core_method": "SMITH (Shared Memory Integrated Tool Hub), a unified cognitive architecture that integrates dynamic tool creation with cross-task experience sharing through hierarchical memory organization.",
          "mechanism": "SMITH organizes memory into procedural, semantic, and episodic components. Tool creation is formalized as iterative code generation in controlled sandbox environments, while experience sharing uses episodic memory retrieval with semantic similarity matching; a curriculum learning strategy re-estimates difficulty using an agent ensemble.",
          "contributions": [
            "Integrates dynamic tool creation and cross-task experience sharing in one hierarchical memory architecture.",
            "Separates procedural, semantic, and episodic memory to expand capabilities while preserving successful execution patterns.",
            "Adds a curriculum learning strategy based on agent-ensemble difficulty re-estimation and evaluates SMITH on GAIA."
          ],
          "reported_results": [
            "SMITH achieves 81.8% Pass@1 accuracy on the GAIA benchmark.",
            "It outperforms state-of-the-art baselines including Alita at 75.2% and Memento at 70.9%.",
            "The authors present the architecture as a foundation for agents that continuously evolve through tool creation and experience accumulation."
          ],
          "limitations": [
            "No explicit limitations are stated in the abstract.",
            "The abstract does not report memory sizes, retrieval thresholds, curriculum details, or ablations isolating tool creation from experience sharing.",
            "The reported evaluation is on GAIA only, so generality beyond that benchmark is not established in the abstract."
          ],
          "claims": [
            {
              "claim_id": "2512.11303-C1",
              "paper_id": "2512.11303",
              "claim_type": "method",
              "claim": "SMITH uses procedural, semantic, and episodic memory components to support capability expansion and preserve successful execution patterns.",
              "evidence_quote": "SMITH organizes agent memory into procedural, semantic, and episodic components, enabling systematic capability expansion while preserving successful execution patterns."
            },
            {
              "claim_id": "2512.11303-C2",
              "paper_id": "2512.11303",
              "claim_type": "reported_result",
              "claim": "SMITH reaches 81.8% Pass@1 on GAIA and outperforms Alita and Memento.",
              "evidence_quote": "Extensive experiments on the GAIA benchmark demonstrate SMITH's effectiveness, achieving 81.8% Pass@1 accuracy and outperforming state-of-the-art baselines including Alita (75.2%) and Memento (70.9%)."
            }
          ]
        }
      ]
    },
    "error": null
  },
  {
    "step": 4,
    "agent": "verification.weak",
    "targets": [
      "2505.16067",
      "2506.06698",
      "2507.23361",
      "2512.18746",
      "2512.11303"
    ],
    "valid": false,
    "output": null,
    "error": "Agent exhausted its request limit without a valid artifact"
  },
  {
    "step": 5,
    "agent": "summary.weak",
    "targets": [
      "2501.19318",
      "2501.13956",
      "2507.21953",
      "2510.06664",
      "2511.10674"
    ],
    "valid": true,
    "output": {
      "summaries": [
        {
          "paper_id": "2501.19318",
          "research_problem": "LLM-based embodied agents lack persistent memory to learn from experience in complex open-world environments like Minecraft.",
          "core_method": "MINDSTORES, an experience-augmented planning framework that maintains a database of past experiences as natural language embeddings of (state, task, plan, outcome) tuples.",
          "mechanism": "Accumulated experiences are represented as natural language embeddings and retrieved to inform an LLM planner, which generates insights to guide plan refinement for novel states and tasks.",
          "contributions": [
            "Introduces MINDSTORES, a framework for building and leveraging mental models through natural interaction.",
            "Represents accumulated experiences as natural language embeddings of (state, task, plan, outcome) tuples for efficient retrieval and reasoning."
          ],
          "reported_results": [
            "MINDSTORES learns and applies knowledge significantly better than existing memory-based LLM planners in the MineDojo environment.",
            "Maintains the flexibility and generalization benefits of zero-shot approaches."
          ],
          "limitations": [
            "The abstract does not report specific quantitative performance metrics or baseline comparisons beyond stating it is 'significantly better'.",
            "The abstract does not detail the specific retrieval mechanism or similarity metric used for the embeddings."
          ],
          "claims": [
            {
              "claim_id": "2501.19318-1",
              "paper_id": "2501.19318",
              "claim_type": "method",
              "claim": "MINDSTORES represents accumulated experiences as natural language embeddings of (state, task, plan, outcome) tuples.",
              "evidence_quote": "The key innovation is representing accumulated experiences as natural language embeddings of (state, task, plan, outcome) tuples, which can then be efficiently retrieved and reasoned over by an LLM planner to generate insights and guide plan refinement for novel states and tasks."
            },
            {
              "claim_id": "2501.19318-2",
              "paper_id": "2501.19318",
              "claim_type": "result",
              "claim": "MINDSTORES outperforms existing memory-based LLM planners in the MineDojo environment.",
              "evidence_quote": "we find that MINDSTORES learns and applies its knowledge significantly better than existing memory-based LLM planners while maintaining the flexibility and generalization benefits of zero-shot approaches"
            }
          ]
        },
        {
          "paper_id": "2501.13956",
          "research_problem": "Existing RAG frameworks for LLM agents are limited to static document retrieval, failing to meet enterprise demands for dynamic knowledge integration from diverse sources.",
          "core_method": "Zep, a memory layer service using Graphiti, a temporally-aware knowledge graph engine that synthesizes unstructured conversational and structured business data.",
          "mechanism": "Graphiti dynamically synthesizes data while maintaining historical relationships, enabling temporal reasoning and cross-session information synthesis.",
          "contributions": [
            "Introduces Zep, a memory layer service that outperforms MemGPT on the DMR benchmark.",
            "Develops Graphiti, a temporally-aware knowledge graph engine for dynamic knowledge integration."
          ],
          "reported_results": [
            "Zep achieves 94.8% accuracy on the DMR benchmark compared to MemGPT's 93.4%.",
            "Zep achieves accuracy improvements of up to 18.5% and reduces response latency by 90% on the LongMemEval benchmark."
          ],
          "limitations": [
            "The abstract does not specify the exact baseline implementations used for the latency comparison.",
            "The abstract does not detail the specific structure of the temporal knowledge graph or how historical relationships are maintained."
          ],
          "claims": [
            {
              "claim_id": "2501.13956-1",
              "paper_id": "2501.13956",
              "claim_type": "method",
              "claim": "Zep uses Graphiti, a temporally-aware knowledge graph engine, to dynamically synthesize unstructured and structured data.",
              "evidence_quote": "Zep addresses this fundamental limitation through its core component Graphiti -- a temporally-aware knowledge graph engine that dynamically synthesizes both unstructured conversational data and structured business data while maintaining historical relationships."
            },
            {
              "claim_id": "2501.13956-2",
              "paper_id": "2501.13956",
              "claim_type": "result",
              "claim": "Zep outperforms MemGPT on the DMR benchmark and improves accuracy on LongMemEval.",
              "evidence_quote": "In the DMR benchmark, which the MemGPT team established as their primary evaluation metric, Zep demonstrates superior performance (94.8% vs 93.4%). Beyond DMR, Zep's capabilities are further validated through the more challenging LongMemEval benchmark"
            }
          ]
        },
        {
          "paper_id": "2507.21953",
          "research_problem": "LLM-based agents for mobile GUI automation lack knowledge of real-life mobile applications, leading to ineffective planning and hallucinations.",
          "core_method": "MapAgent, a framework that leverages memory constructed from historical trajectories to augment current task planning.",
          "mechanism": "A trajectory-based memory mechanism transforms task execution trajectories into a structured page-memory database, and a coarse-to-fine planning approach retrieves relevant pages based on similarity to inject into the LLM planner.",
          "contributions": [
            "Proposes a trajectory-based memory mechanism that creates a reusable page-memory database from historical trajectories.",
            "Introduces a coarse-to-fine task planning approach that retrieves relevant pages to compensate for LLM deficiencies in understanding real-world app scenarios."
          ],
          "reported_results": [
            "MapAgent achieves superior performance to existing methods in real-world scenarios.",
            "The framework uses a dual-LLM architecture for task execution to ensure effective tracking of task progress."
          ],
          "limitations": [
            "The abstract does not provide specific quantitative performance metrics or benchmark names.",
            "The abstract does not detail the similarity metric used for retrieving relevant pages from the memory database."
          ],
          "claims": [
            {
              "claim_id": "2507.21953-1",
              "paper_id": "2507.21953",
              "claim_type": "method",
              "claim": "MapAgent uses a trajectory-based memory mechanism to transform task execution trajectories into a reusable page-memory database.",
              "evidence_quote": "we first propose a trajectory-based memory mechanism that transforms task execution trajectories into a reusable and structured page-memory database. Each page within a trajectory is extracted as a compact yet comprehensive snapshot, capturing both its UI layout and functional context."
            },
            {
              "claim_id": "2507.21953-2",
              "paper_id": "2507.21953",
              "claim_type": "method",
              "claim": "MapAgent retrieves relevant pages from the memory database based on similarity to inject into the LLM planner.",
              "evidence_quote": "we introduce a coarse-to-fine task planning approach that retrieves relevant pages from the memory database based on similarity and injects them into the LLM planner to compensate for potential deficiencies in understanding real-world app scenarios"
            }
          ]
        },
        {
          "paper_id": "2510.06664",
          "research_problem": "Existing agents rely on fixed tools, limiting flexibility in selecting the most suitable tool for specific tasks, unlike humans who learn tool capabilities through interaction.",
          "core_method": "ToolMem, a framework that enables agents to develop memories of tool capabilities from previous interactions by summarizing strengths and weaknesses.",
          "mechanism": "Agents store summarized tool capabilities in memory; at inference, they retrieve relevant entries to select the best tool for individual tasks.",
          "contributions": [
            "Proposes ToolMem to enable agents to learn and store tool capabilities from previous interactions.",
            "Demonstrates that memory-augmented agents can predict tool performance and select optimal tools more accurately."
          ],
          "reported_results": [
            "ToolMem-augmented agents predict tool performance 14.8% and 28.7% more accurately across text and multimodal generation scenarios.",
            "ToolMem facilitates optimal tool selection by 21% and 24% absolute increases in respective scenarios."
          ],
          "limitations": [
            "The abstract does not specify the exact neural tools used in the evaluation beyond mentioning text and text-to-image generation.",
            "The abstract does not detail the retrieval mechanism for selecting relevant entries from ToolMem at inference time."
          ],
          "claims": [
            {
              "claim_id": "2510.06664-1",
              "paper_id": "2510.06664",
              "claim_type": "method",
              "claim": "ToolMem enables agents to develop memories of tool capabilities by summarizing strengths and weaknesses from previous interactions.",
              "evidence_quote": "we propose ToolMem that enables agents to develop memories of tool capabilities from previous interactions, by summarizing their strengths and weaknesses and storing them in memory; at inference, the agent can retrieve relevant entries from ToolMem, and select the best tool to solve individual tasks more accurately."
            },
            {
              "claim_id": "2510.06664-2",
              "paper_id": "2510.06664",
              "claim_type": "result",
              "claim": "ToolMem improves tool performance prediction and selection accuracy in text and multimodal generation scenarios.",
              "evidence_quote": "Compared to no-memory, generic agents, we find ToolMem-augmented agents predict tool performance 14.8% and 28.7% more accurately across text and multimodal generation scenarios. Moreover, ToolMem facilitates optimal tool selection among multiple choices by 21% and 24% absolute increases in respective scenarios."
            }
          ]
        },
        {
          "paper_id": "2511.10674",
          "research_problem": "LLMs struggle with database-specific schemas and tacit domain knowledge in text-to-SQL tasks, requiring continual learning from human feedback.",
          "core_method": "A framework for continual learning from human feedback where a learning agent distills revealed knowledge from natural language feedback into a structured memory.",
          "mechanism": "The agent refines queries based on feedback, distills the knowledge, and stores it in a structured memory to improve execution accuracy on future tasks.",
          "contributions": [
            "Introduces a framework for continual learning from human feedback in text-to-SQL.",
            "Designs and evaluates multiple variations of a learning agent architecture that vary in how they capture and retrieve past experiences."
          ],
          "reported_results": [
            "Memory-augmented agents, particularly the Procedural Agent, achieve significant accuracy gains and error reduction on the BIRD benchmark Dev set.",
            "The results highlight the importance of transforming tacit human expertise into reusable knowledge."
          ],
          "limitations": [
            "The abstract does not specify the exact accuracy gains or error reduction percentages.",
            "The abstract does not detail the specific structure of the 'structured memory' or the retrieval mechanism used by the Procedural Agent."
          ],
          "claims": [
            {
              "claim_id": "2511.10674-1",
              "paper_id": "2511.10674",
              "claim_type": "method",
              "claim": "The framework distills knowledge from human feedback and stores it in a structured memory for reuse on future tasks.",
              "evidence_quote": "a learning agent receives natural language feedback to refine queries and distills the revealed knowledge for reuse on future tasks. This distilled knowledge is stored in a structured memory, enabling the agent to improve execution accuracy over time."
            },
            {
              "claim_id": "2511.10674-2",
              "paper_id": "2511.10674",
              "claim_type": "result",
              "claim": "Memory-augmented agents, particularly the Procedural Agent, achieve significant accuracy gains on the BIRD benchmark.",
              "evidence_quote": "Experiments on the BIRD benchmark Dev set show that memory-augmented agents, particularly the Procedural Agent, achieve significant accuracy gains and error reduction by leveraging human-in-the-loop feedback."
            }
          ]
        }
      ]
    },
    "error": null
  },
  {
    "step": 7,
    "agent": "verification.strong",
    "targets": [
      "review"
    ],
    "valid": true,
    "output": {
      "target_id": "review",
      "target_version": 1,
      "target_type": "review",
      "passed": true,
      "issues": [
        {
          "kind": "factual_error",
          "severity": "minor",
          "description": "Section 6 states that named comparators are limited to Alita and Memento, MemGPT, and a GPT-4o agent baseline. MemEvolve's abstract in fact names two further comparators (SmolAgent and Flash-Searcher), so the enumeration is incomplete as written, even though the broader point (no shared benchmark/baseline across the set) survives.",
          "source_evidence": "MemEvolve abstract: \"improving frameworks such as SmolAgent and Flash-Searcher by up to 17.06%\". The review's Section 6 says comparators \"are named only against Alita and Memento [arXiv:2512.11303], MemGPT [arXiv:2501.13956], and a GPT-4o agent baseline [arXiv:2506.06698]\" and does not mention SmolAgent or Flash-Searcher anywhere.",
          "suggested_fix": "Amend to something like: \"the only named comparators are Alita and Memento [arXiv:2512.11303], MemGPT [arXiv:2501.13956], a GPT-4o agent baseline [arXiv:2506.06698], and the SmolAgent and Flash-Searcher frameworks improved by MemEvolve [arXiv:2512.18746]; none of these comparisons is shared across papers.\""
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "Conclusion (2) in Section 5 supports the claim that \"the strongest reported numbers come from systems that distil before storing\" with three citations, one of which (the text-to-SQL continual-learning paper) reports no numerical results at all. The review elsewhere states that this paper gives only qualitative claims, so the citation is internally inconsistent with the review's own evidence assessment. The abstraction claim is also an uncontrolled cross-benchmark inference, which the review does acknowledge.",
          "source_evidence": "Text-to-SQL abstract reports only that \"memory-augmented agents, particularly the Procedural Agent, achieve significant accuracy gains and error reduction\" with no numbers; the review's Section 6 states that three papers \"report no quantitative results at all ... [arXiv:2511.10674]\". Section 5 nonetheless cites [arXiv:2511.10674] in support of \"the strongest reported numbers\".",
          "suggested_fix": "Either drop [arXiv:2511.10674] from that citation cluster and keep it as an example of distillation without quantitative support, or rephrase to \"the largest reported gains come from systems that distil before storing [arXiv:2507.23361][arXiv:2506.06698], with distillation also adopted without reported numbers in [arXiv:2511.10674]\"."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "CER is placed in the similarity-retrieval family and described in Section 4 as retrieving \"by resemblance between the current situation and stored records\", but its abstract only says the agent retrieves \"relevant knowledge\" from the synthesised buffer. No similarity criterion, metric, or matching function is reported, so the family assignment is the reviewer's inference rather than a reported method detail and should be marked as such.",
          "source_evidence": "CER abstract: \"allowing the agents to retrieve and augment themselves with relevant knowledge in new tasks, enhancing their adaptability in complex environments.\" No similarity, embedding, or ranking mechanism is named.",
          "suggested_fix": "Hedge the placement, e.g. \"CER retrieves relevant entries from its synthesised buffer; the abstract does not state the matching criterion, so its inclusion in this family is an inference from the term 'relevant' rather than a reported similarity function.\""
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "Section 4 says SMITH \"routes among procedural, semantic, and episodic components\". The abstract reports that memory is organised into these components and that experience sharing occurs via episodic retrieval with semantic similarity matching; it does not describe a routing or dispatch mechanism across components.",
          "source_evidence": "SMITH abstract: \"SMITH organizes agent memory into procedural, semantic, and episodic components ... and experience sharing through episodic memory retrieval with semantic similarity matching.\"",
          "suggested_fix": "Replace \"routes among\" with \"separates memory into procedural, semantic, and episodic components and retrieves shared experience from the episodic component by semantic similarity [arXiv:2512.11303]\"."
        },
        {
          "kind": "missing_information",
          "severity": "minor",
          "description": "The count \"Eight of the ten abstracts omit the retrieval scoring rule, threshold, or index size\" is not traceable from the supplied abstracts: at most two abstracts name a similarity criterion (SMITH's \"semantic similarity matching\", MapAgent's \"based on similarity\"), and none reports a scoring function, threshold, index size, or number of retrieved entries. The figure should be replaced with a claim that is directly checkable.",
          "source_evidence": "Only SMITH (\"semantic similarity matching\") and MapAgent (\"based on similarity\") name a matching criterion; MINDSTORES says experiences \"can then be efficiently retrieved\" without a rule. No abstract reports a threshold, index size, or retrieval count.",
          "suggested_fix": "Rephrase as: \"At most two abstracts name similarity as the retrieval criterion and none reports a scoring function, threshold, index size, or number of retrieved entries, so no selection mechanism here can be replicated from its abstract.\" Apply the same correction to the corresponding limitations entry."
        },
        {
          "kind": "factual_error",
          "severity": "minor",
          "description": "The evidence-matrix row for the text-to-SQL paper lists \"memory structure\" as not reported, but the abstract does state that distilled knowledge is kept in a structured memory and that the evaluated agent variants differ in how they capture and retrieve past experiences. What is missing is the concrete schema and the numeric results, not the existence of a structured memory.",
          "source_evidence": "Text-to-SQL abstract: \"This distilled knowledge is stored in a structured memory ... We design and evaluate multiple variations of a learning agent architecture that vary in how they capture and retrieve past experiences.\"",
          "suggested_fix": "Change the \"Not reported\" cell to \"percentages, memory schema, retrieval variations' details\" so it does not deny the structured memory the abstract describes."
        },
        {
          "kind": "missing_information",
          "severity": "minor",
          "description": "Section 6 asserts flatly that ablations are not reported for CER, but the CER abstract states that a \"comprehensive analysis\" was conducted to prove efficiency and validity. The abstract does not say whether that analysis includes component ablations, so the absence claim should be scoped to what the abstracts specify rather than asserted outright.",
          "source_evidence": "CER abstract: \"We also conduct a comprehensive analysis on it to prove its efficiency, validity and understand it better.\" The abstract does not enumerate the analyses performed.",
          "suggested_fix": "Write: \"The abstracts do not specify ablations that isolate retrieval from generation, tool creation, or curriculum [arXiv:2506.06698][arXiv:2507.23361][arXiv:2512.11303]; CER reports a 'comprehensive analysis' whose components are not described.\""
        }
      ]
    },
    "error": null
  }
]
```


### Final Judge



```json
{
  "quality": 0.6475,
  "judgment": {
    "factual_accuracy": 0.55,
    "research_coverage": 0.55,
    "cross_paper_synthesis": 0.7,
    "citation_accuracy": 0.95,
    "instruction_compliance": 0.75,
    "major_errors": [
      "False statement about the evidence base: the review asserts 'the supplied evidence contains nothing from 2022–2024', but the candidate set includes 2024 papers (2405.13034, 2407.16695, 2409.14488, 2410.02644, 2412.03338), at least two of which concern experience-based memory retrieval in agents.",
      "Unsupported use of 2511.10674 as evidence for 'the strongest reported numbers': its abstract reports no figures, only 'significant accuracy gains and error reduction' on BIRD Dev, so it cannot support a claim about strongest reported numbers.",
      "Cross-metric ranking presented as if commensurable: 73.0% Pass@1 (SWE-Bench Verified, 2507.23361), 81.8% Pass@1 (GAIA, 2512.11303), 36.7% success (WebArena, 2506.06698) and 21/24-point selection gains (2510.06664) are used to argue abstraction beats storage volume without noting that the metrics, tasks and backbones differ, so the inference is not warranted by the abstracts.",
      "Overreaching negative claim: 'comparators are named only against Alita and Memento [2512.11303], MemGPT [2501.13956], and a GPT-4o agent baseline [2506.06698]' ignores ToolMem's 'no-memory, generic agents' baseline (2510.06664) and MemEvolve's comparison to SmolAgent and Flash-Searcher (2512.18746), both named in the abstracts.",
      "Minor mischaracterisation: CER is said to synthesise 'past trajectories' (2506.06698 abstract says 'past experiences' into a dynamic memory buffer), and 2511.10674 is said to distil 'a rule' where the abstract says distilled knowledge stored in a structured memory.",
      "Tension in the claim that 'no abstract in this set reports a calibrated threshold, a learned re-ranker, or a re-ranking stage': SMITH states semantic similarity matching (2512.11303) and MemEvolve meta-evolves the retrieve module (2512.18746); the review hedges on MemEvolve but the blanket negative is imprecise.",
      "Scope framing error propagates into the method-family overview: because 2022–2024 material is declared absent, the review never tests whether similarity-based retrieval, distilled abstraction or memory-quality regulation are 2025 innovations or continuations of earlier work, which the task's 2022–2025 window explicitly asks for."
    ],
    "evaluation_reason": "Numbers and mechanisms are mostly reported faithfully: CER (2506.06698) 36.7%/31.9% and 51.0% relative gain over the GPT-4o baseline; SWE-Exp (2507.23361) 73.0% Pass@1 on SWE-Bench Verified with Claude 4 Sonnet; SMITH (2512.11303) 81.8% on GAIA vs Alita 75.2% and Memento 70.9%; Zep (2501.13956) 94.8% vs 93.4% on DMR, up to 18.5% accuracy and 90% latency reduction on LongMemEval; ToolMem (2510.06664) 14.8%/28.7% prediction and 21/24 absolute selection gains; MemEvolve (2512.18746) up to 17.06% and twelve distilled memory systems. The experience-following, error-propagation and 'future task evaluations as free quality labels' claims (2505.16067) and the MINDSTORES (state, task, plan, outcome) tuple description (2501.19318) match the abstracts. However, the review opens with a demonstrably false statement about the candidate set ('nothing from 2022–2024') and thereby omits relevant 2024 work such as LLMTraveler (2412.03338), which describes a memory system that 'learns from past experiences and makes decisions by balancing retrieved data and personality traits', and the XR training assistant (2405.13034), which acts 'based on past experiences'. That omission weakens coverage of the first research question and makes the historical framing unsupported. The synthesis is well organised (method families, evidence matrix with an explicit 'not reported' column, conditions under which conclusions hold, reported-versus-inferred separation), but several cross-paper inferences outrun the abstracts: ranking 'strongest numbers' across incomparable benchmarks, using a paper with no reported figures (2511.10674) as support, and an over-broad comparator claim. Citation practice is essentially clean: ten arXiv IDs, all from the candidate set, correctly matched to titles and content, consistent format, no fabricated identifiers or metadata. Instruction compliance is good on structure, word count (1457, within 1350–1650), English, the 10–15 citation bound, and explicit flagging of unreported details, but the failure to cover the stated 2022–2025 window with available evidence and the resulting false scope claim reduce compliance.",
    "evidence": [
      "2505.16067: abstract reports the experience-following property, error propagation, misaligned experience replay, and that 'future task evaluations can serve as free quality labels'; review's rendering is accurate.",
      "2506.06698: 'CER accumulates and synthesizes past experiences into a dynamic memory buffer' (not 'past trajectories'); 31.9% on VisualWebArena and 36.7% average on WebArena with 51.0% relative improvement over GPT-4o, as the review states.",
      "2507.23361: 'Pass@1 resolution rate of 73.0% on SWE-Bench Verified using ... Claude 4 Sonnet' and a multi-faceted bank of successful and failed repairs; review accurate.",
      "2512.11303: 81.8% Pass@1 on GAIA versus Alita 75.2% and Memento 70.9%; procedural/semantic/episodic memory with 'episodic memory retrieval with semantic similarity matching' — the similarity statement undercuts the review's blanket claim that no abstract reports a scoring rule.",
      "2501.13956: 94.8% vs 93.4% on DMR (MemGPT), up to 18.5% accuracy improvement and 90% latency reduction on LongMemEval via Graphiti; review accurate.",
      "2510.06664: 14.8% and 28.7% more accurate tool-performance prediction and 21%/24% absolute selection gains versus 'no-memory, generic agents' — a comparator the review's 'comparators are named only against ...' sentence omits.",
      "2512.18746: 'improving frameworks such as SmolAgent and Flash-Searcher by up to 17.06%' and twelve memory systems distilled into encode/store/retrieve/manage; SmolAgent/Flash-Searcher are named comparators omitted from the review's comparator list.",
      "2511.10674: abstract reports only 'significant accuracy gains and error reduction' on BIRD Dev, with no percentages; it cannot substantiate the review's claim that the strongest reported numbers come from distilling systems.",
      "2501.19318: experiences represented as natural language embeddings of (state, task, plan, outcome) tuples that 'can then be efficiently retrieved'; 'significantly better than existing memory-based LLM planners' in MineDojo — review accurate, including the note that no metric is given.",
      "2507.21953: page-snapshot memory with 'coarse-to-fine' retrieval 'based on similarity' and 'superior performance to existing methods' in real-world scenarios; review accurate that the similarity metric and numbers are unreported.",
      "2412.03338 (candidate set, 2024): LLMTraveler 'integrates an LLM as its core, equipped with a memory system that learns from past experiences and makes decisions by balancing retrieved data and personality traits' — directly relevant to experience selection and omitted by the review.",
      "2405.13034 (candidate set, 2024): agent 'integrate[s] LLM with memory, planning, and interaction ... enabling agents to decide their actions based on past experiences' — contradicts the review's claim that nothing from 2022–2024 was supplied."
    ]
  },
  "usage": {
    "prompt_tokens": 34503,
    "completion_tokens": 14574,
    "reasoning_tokens": 12714,
    "answer_tokens": 1860,
    "total_tokens": 49077,
    "cached_tokens": 16896,
    "api_calls": 2,
    "latency": 64.98162004258484
  }
}
```


## episode-0010 · Offline-to-online learning

Task `a6bed92c61f4730b448f`，review v3，1812 词。工作流 430,585 Token，评审 23,922 Token。终止原因 `no_legal_action`。

### Original instruction

Write a literature review in English on Offline-to-online learning within Offline reinforcement learning. Cover papers first submitted from 2015 through 2025. Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories. Address the following questions. How does learning from online interaction build on offline training? Which mechanisms distinguish the approaches, and where might one study fit more than one category? Use sections on classification criteria, method families and representative studies, and boundary cases. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.

### Final review

## Offline-to-Online Reinforcement Learning: How Online Interaction Builds on Offline Training

Offline-to-online (OtO) reinforcement learning (RL) studies how a policy trained on a fixed dataset can be improved by later interaction with the environment. The fifteen papers discussed here, first submitted between 2021 and 2025, share a diagnosis: offline value estimates are unreliable away from the data, so switching to online updates can produce a sharp drop before recovery. They differ in what they change to manage that transition. This review classifies them by mechanism, states the basis for each category, answers how online interaction builds on offline training, and identifies studies that span categories. Findings are attributed to the cited authors; statements about how categories relate are our synthesis.

## Classification Criteria

Two caveats shape the classification. First, several papers treat OtO as one of several evaluated settings rather than as their headline contribution: FQL [arXiv:2502.02538] reports results across "73 ... OGBench and D4RL tasks in offline RL and offline-to-online RL", and SSCP [arXiv:2506.21427] "scales effectively to offline, offline-to-online, and online RL settings". Family assignment therefore reflects the mechanism described in each abstract, not the paper's framing. Second, benchmark work is included as infrastructure: D5RL [arXiv:2408.08441] "supports both offline RL and online fine-tuning evaluation, with some of the tasks specifically designed to require both pre-training and fine-tuning".

The categories answer one question: what does the method change so that online updates do not destroy the offline solution? Five answers recur: the scale and conservatism of the value function; the policy's support constraint; an uncertainty signal that gates which objective or policy applies; the exploration objective that governs data collection; and the policy class or improvement operator. A sixth, smaller group changes data reuse through a learned model.

## Method Families and Representative Studies

**Value calibration.** Cal-QL [arXiv:2303.05479] learns "a conservative value function initialization that underestimates the value of the learned policy from offline data, while also being calibrated, in the sense that the learned Q-values are at a reasonable scale". Calibration is defined as a lower bound on the true value of the learned policy and an upper bound on a suboptimal reference policy, "which may simply be the behavior policy". The authors report that "Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper"; the abstract does not identify the remaining tasks, so a "2/11" remainder would be our arithmetic, not a reported figure.

**Support constraints.** SPOT [arXiv:2202.06239] "adopts a VAE-based density estimator to explicitly model the support set of behavior policy" and adds a density-based regularizer that "can be plugged non-intrusively into off-the-shelf off-policy RL algorithms". The basis for this category is that the constraint acts on the policy's support rather than on the value scale; the abstract reports no calibration property or value bound. Its pluggable design links it to OtO: "offline pretrained models from SPOT can also be applied to perform online fine-tuning seamlessly". Beeson and Montana [arXiv:2303.14716] study the same mechanism from the cost side, reporting that behavioural cloning in policy updates allows "sufficient penalisation ... with a much smaller ensemble size" and can "facilitate stable online fine tuning ... while avoiding severe performance drops".

**Uncertainty-gated adaptation.** Here an explicit uncertainty estimate decides which objective or policy applies. SUNG [arXiv:2306.07541] "quantifies uncertainty via a VAE-based state-action visitation density estimator", explores by selecting "informative actions with both high value and high uncertainty", and applies "conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples". BAQ [arXiv:2511.03695] derives a behavior-consistency signal from "an implicit behavioral model derived from offline data" and uses a dual-objective loss that "aligns the online policy toward the offline behavior when uncertainty is high" and "gradually relaxes this constraint as more confident online experience is accumulated". Neggatu et al. [arXiv:2503.12222] switch between "a pure off-policy RL agent ... and a behavioural cloning (BC) agent", driven by epistemic uncertainty from the RL model and a dataset-derived aleatoric measure, and report that this "naturally extend[s] our method to the domain of offline to online fine-tuning". In all three the uncertainty estimate is a control variable, not the optimized quantity.

**Exploration objectives.** PTGOOD [arXiv:2310.05723] forgoes constraints and "frames OtO RL as an exploration problem", using "a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy". It draws on the Conditional Entropy Bottleneck so that online data "provide[s] new information relevant to improving the final deployment policy without altering rewards", motivated by the authors' argument that intrinsic rewards add instability through reward modification and that UCB methods are myopic. The abstract reports no uncertainty estimator, distinguishing this family from the previous one.

**Policy class and improvement operator.** ODT [arXiv:2202.05607] blends offline pretraining and online finetuning in a sequence-modeling framework using "sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning". PA-RL [arXiv:2412.06685] "replace[s] the policy improvement step with a universal supervised learning loss applied to optimized actions", sampling several actions, re-ranking them with the Q-function, and refining them by gradient steps, so that diffusion and transformer policies can be trained by actor-critic RL. The authors report gains "up to 2 times" in performance and sample efficiency and, with Cal-QL, autonomous real-world fine-tuning of OpenVLA, "improving from 40% to 70% in the real world in 40 minutes". FQL [arXiv:2502.02538] trains "an expressive one-step policy with RL, rather than directly guiding an iterative flow policy to maximize values", avoiding unstable recursive backpropagation and costly iterative sampling; SSCP [arXiv:2506.21427] likewise predicts "direct completion vectors from intermediate flow samples" for one-shot generation, reporting "substantial gains in speed and adaptability over diffusion-based baselines".

**Model-based reuse.** MOTO [arXiv:2401.03306] is "an on-policy model-based method that can efficiently reuse prior data through model-based value expansion and policy regularization, while preventing model exploitation by controlling epistemic uncertainty". Its abstract motivates this by distribution shifts, off-dynamics data, and non-stationary rewards, and reports solving "tasks from the MetaWorld benchmark and the Franka Kitchen robot manipulation environment completely from images", which the authors describe as the first such result for Franka Kitchen from pixels.

## How Online Interaction Builds on Offline Training

Across these families, online interaction is used for different things. In Cal-QL [arXiv:2303.05479], the offline phase supplies a value function whose scale is already informative, so online updates correct rather than re-learn; calibration is presented as the property that "enables effective online fine-tuning by taking the benefits of offline initializations". In SUNG [arXiv:2306.07541] the offline phase supplies a density model reused online to route each sample to a conservative or standard objective, so online data gradually displaces the conservative regime. In BAQ [arXiv:2511.03695] the offline behavior model provides a reference against which online deviation is measured and progressively permitted; the authors report "faster recovery, improved robustness, and higher overall performance" than prior OtO approaches, though the abstract does not name the benchmarks. PTGOOD [arXiv:2310.05723] uses the offline policy only as a starting point and treats online data collection as the lever, reporting improved returns "in several continuous control tasks" without naming them.

The sequence-model papers frame the question differently. ODT [arXiv:2202.05607] is reported as "competitive with the state-of-the-art in absolute performance on the D4RL benchmark but show[ing] much more significant gains during the finetuning procedure", which the authors present as evidence for their unified framework rather than as a general claim that offline pretraining always helps. MADT [arXiv:2112.02845] extends the question to multi-agent settings, reporting that "the pre-trained MADT significantly improves sample efficiency" on online tasks and that the model transfers across agent types. D5RL [arXiv:2408.08441] supplies tasks designed to require both phases, a precondition for comparing such claims. Our reading is that these results jointly support the weaker claim that offline initialization can accelerate online learning when the transition is managed, not the stronger claim that it always does.

## Boundary Cases

Several studies resist single placement. SUNG [arXiv:2306.07541] is our primary example: its control variable is uncertainty, but it also applies conservative offline objectives to high-uncertainty samples, the same ingredient that anchors the support-constraint family. We treat the uncertainty gate as primary because the abstract describes the conservative objective as conditional on the uncertainty estimate. BAQ [arXiv:2511.03695] is a second: its "implicit behavioral model" is a data-derived reference, which we read as a representation-level component, while the relaxation schedule is uncertainty-driven; the abstract does not describe the model's architecture, so the representation reading is an inference.

ODT [arXiv:2202.05607] is a third case. We place it in the policy-class family because its policy is an autoregressive sequence model, but its stated mechanism is a training objective, the sequence-level entropy regularizer, which also serves an exploration role; the abstract does not say which is responsible for the reported finetuning gains. PA-RL [arXiv:2412.06685] spans two categories by composition: its reported OpenVLA experiment pairs the policy-agnostic improvement operator with Cal-QL, so one result draws on both the policy-class and value-calibration families. Li et al. [arXiv:2110.10905] propose "a unified offline-to-online RL framework that resolves the transition performance drop issue" and add goal-aware state information plus an unsupervised representation module, but the abstract does not report the framework's transition mechanism, so we record it as an evidence gap rather than assign a family.

## Limitations and Evidence Gaps

Several comparisons needed for a stronger synthesis are not reported. Cal-QL's abstract gives the 9/11 figure but not the tasks where it did not outperform [arXiv:2303.05479]. SUNG does not specify how many D4RL environments and datasets were used [arXiv:2306.07541]; BAQ does not name its benchmarks [arXiv:2511.03695]; PTGOOD does not give the number of continuous control tasks [arXiv:2310.05723]; ODT does not give the number of D4RL tasks [arXiv:2202.05607]. FQL reports no numerical scores [arXiv:2502.02538], SSCP gives no numbers for its gains [arXiv:2506.21427], and MOTO reports solving tasks but no quantitative comparisons [arXiv:2401.03306]. PA-RL reports conditions and results but not per-task variance, hyperparameters, or the authors' own stated limitations [arXiv:2412.06685]. SPOT and Beeson and Montana report no numerical values [arXiv:2202.06239, arXiv:2303.14716], as do the policy-switching and MADT abstracts [arXiv:2503.12222, arXiv:2112.02845]. Li et al. report neither quantitative results nor specific tasks [arXiv:2110.10905], and D5RL reports design rather than results [arXiv:2408.08441]. Because evaluation suites differ and several numbers are absent, cross-paper performance comparison is not warranted from these abstracts alone.

## Concluding Synthesis

Within the selected papers, the mechanisms that distinguish OtO approaches are value calibration, support constraints, uncertainty gating, exploration objectives, policy-class design, and model-based reuse. They are complementary rather than competing: calibration and constraints control what the offline phase hands over, uncertainty gating and exploration control how quickly online data is trusted, and policy-class work controls which policies can receive these updates at all. The boundary cases show that the categories describe mechanisms rather than papers, since SUNG, BAQ, ODT, and the PA-RL and Cal-QL combination each draw on more than one. The main obstacle to firmer conclusions is reporting: several abstracts omit the task counts, baselines, or numerical results needed to compare mechanisms, and benchmark efforts such as D5RL [arXiv:2408.08441] address this by design. Whether any single combination is preferable across domains and dataset qualities is not established by the evidence reviewed here.

### 正文引文及对应的原始摘要


**2502.02538 · Flow Q-Learning**

We present flow Q-learning (FQL), a simple and performant offline reinforcement learning (RL) method that leverages an expressive flow-matching policy to model arbitrarily complex action distributions in data. Training a flow policy with RL is a tricky problem, due to the iterative nature of the action generation process. We address this challenge by training an expressive one-step policy with RL, rather than directly guiding an iterative flow policy to maximize values. This way, we can completely avoid unstable recursive backpropagation, eliminate costly iterative action generation at test time, yet still mostly maintain expressivity. We experimentally show that FQL leads to strong performance across 73 challenging state- and pixel-based OGBench and D4RL tasks in offline RL and offline-to-online RL. Project page: https://seohong.me/projects/fql/


**2506.21427 · Flow-Based Single-Step Completion for Efficient and Expressive Policy Learning**

Generative models such as diffusion and flow-matching offer expressive policies for offline reinforcement learning (RL) by capturing rich, multimodal action distributions, but their iterative sampling introduces high inference costs and training instability due to gradient propagation across sampling steps. We propose the Single-Step Completion Policy (SSCP), a generative policy trained with an augmented flow-matching objective to predict direct completion vectors from intermediate flow samples, enabling accurate, one-shot action generation. In an off-policy actor-critic framework, SSCP combines the expressiveness of generative models with the training and inference efficiency of unimodal policies, without requiring long backpropagation chains. Our method scales effectively to offline, offline-to-online, and online RL settings, offering substantial gains in speed and adaptability over diffusion-based baselines. We further extend SSCP to goal-conditioned RL, enabling flat policies to exploit subgoal structures without explicit hierarchical inference. SSCP achieves strong results across standard offline RL and behavior cloning benchmarks, positioning it as a versatile, expressive, and efficient framework for deep RL and sequential decision-making. The code is available at https://github.com/PrajwalKoirala/SSCP-Single-Step-Completion-Policy.


**2408.08441 · D5RL: Diverse Datasets for Data-Driven Deep Reinforcement Learning**

Offline reinforcement learning algorithms hold the promise of enabling data-driven RL methods that do not require costly or dangerous real-world exploration and benefit from large pre-collected datasets. This in turn can facilitate real-world applications, as well as a more standardized approach to RL research. Furthermore, offline RL methods can provide effective initializations for online finetuning to overcome challenges with exploration. However, evaluating progress on offline RL algorithms requires effective and challenging benchmarks that capture properties of real-world tasks, provide a range of task difficulties, and cover a range of challenges both in terms of the parameters of the domain (e.g., length of the horizon, sparsity of rewards) and the parameters of the data (e.g., narrow demonstration data or broad exploratory data). While considerable progress in offline RL in recent years has been enabled by simpler benchmark tasks, the most widely used datasets are increasingly saturating in performance and may fail to reflect properties of realistic tasks. We propose a new benchmark for offline RL that focuses on realistic simulations of robotic manipulation and locomotion environments, based on models of real-world robotic systems, and comprising a variety of data sources, including scripted data, play-style data collected by human teleoperators, and other data sources. Our proposed benchmark covers state-based and image-based domains, and supports both offline RL and online fine-tuning evaluation, with some of the tasks specifically designed to require both pre-training and fine-tuning. We hope that our proposed benchmark will facilitate further progress on both offline RL and fine-tuning algorithms. Website with code, examples, tasks, and data is available at \url{https://sites.google.com/view/d5rl/}


**2303.05479 · Cal-QL: Calibrated Offline RL Pre-Training for Efficient Online Fine-Tuning**

A compelling use case of offline reinforcement learning (RL) is to obtain a policy initialization from existing datasets followed by fast online fine-tuning with limited interaction. However, existing offline RL methods tend to behave poorly during fine-tuning. In this paper, we devise an approach for learning an effective initialization from offline data that also enables fast online fine-tuning capabilities. Our approach, calibrated Q-learning (Cal-QL), accomplishes this by learning a conservative value function initialization that underestimates the value of the learned policy from offline data, while also being calibrated, in the sense that the learned Q-values are at a reasonable scale. We refer to this property as calibration, and define it formally as providing a lower bound on the true value function of the learned policy and an upper bound on the value of some other (suboptimal) reference policy, which may simply be the behavior policy. We show that offline RL algorithms that learn such calibrated value functions lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning. In practice, Cal-QL can be implemented on top of the conservative Q learning (CQL) for offline RL within a one-line code change. Empirically, Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper. Code and video are available at https://nakamotoo.github.io/Cal-QL


**2202.06239 · Supported Policy Optimization for Offline Reinforcement Learning**

Policy constraint methods to offline reinforcement learning (RL) typically utilize parameterization or regularization that constrains the policy to perform actions within the support set of the behavior policy. The elaborative designs of parameterization methods usually intrude into the policy networks, which may bring extra inference cost and cannot take full advantage of well-established online methods. Regularization methods reduce the divergence between the learned policy and the behavior policy, which may mismatch the inherent density-based definition of support set thereby failing to avoid the out-of-distribution actions effectively. This paper presents Supported Policy OpTimization (SPOT), which is directly derived from the theoretical formalization of the density-based support constraint. SPOT adopts a VAE-based density estimator to explicitly model the support set of behavior policy and presents a simple but effective density-based regularization term, which can be plugged non-intrusively into off-the-shelf off-policy RL algorithms. SPOT achieves the state-of-the-art performance on standard benchmarks for offline RL. Benefiting from the pluggable design, offline pretrained models from SPOT can also be applied to perform online fine-tuning seamlessly.


**2303.14716 · Balancing policy constraint and ensemble size in uncertainty-based offline reinforcement learning**

Offline reinforcement learning agents seek optimal policies from fixed data sets. With environmental interaction prohibited, agents face significant challenges in preventing errors in value estimates from compounding and subsequently causing the learning process to collapse. Uncertainty estimation using ensembles compensates for this by penalising high-variance value estimates, allowing agents to learn robust policies based on data-driven actions. However, the requirement for large ensembles to facilitate sufficient penalisation results in significant computational overhead. In this work, we examine the role of policy constraints as a mechanism for regulating uncertainty, and the corresponding balance between level of constraint and ensemble size. By incorporating behavioural cloning into policy updates, we show empirically that sufficient penalisation can be achieved with a much smaller ensemble size, substantially reducing computational demand while retaining state-of-the-art performance on benchmarking tasks. Furthermore, we show how such an approach can facilitate stable online fine tuning, allowing for continued policy improvement while avoiding severe performance drops.


**2306.07541 · A Simple Unified Uncertainty-Guided Framework for Offline-to-Online Reinforcement Learning**

Offline reinforcement learning (RL) provides a promising solution to learning an agent fully relying on a data-driven paradigm. However, constrained by the limited quality of the offline dataset, its performance is often sub-optimal. Therefore, it is desired to further finetune the agent via extra online interactions before deployment. Unfortunately, offline-to-online RL can be challenging due to two main challenges: constrained exploratory behavior and state-action distribution shift. In view of this, we propose a Simple Unified uNcertainty-Guided (SUNG) framework, which naturally unifies the solution to both challenges with the tool of uncertainty. Specifically, SUNG quantifies uncertainty via a VAE-based state-action visitation density estimator. To facilitate efficient exploration, SUNG presents a practical optimistic exploration strategy to select informative actions with both high value and high uncertainty. Moreover, SUNG develops an adaptive exploitation method by applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples to smoothly bridge offline and online stages. SUNG achieves state-of-the-art online finetuning performance when combined with different offline RL methods, across various environments and datasets in D4RL benchmark. Codes are made publicly available in https://github.com/guosyjlu/SUNG.


**2511.03695 · Behavior-Adaptive Q-Learning: A Unifying Framework for Offline-to-Online RL**

Offline reinforcement learning (RL) enables training from fixed data without online interaction, but policies learned offline often struggle when deployed in dynamic environments due to distributional shift and unreliable value estimates on unseen state-action pairs. We introduce Behavior-Adaptive Q-Learning (BAQ), a framework designed to enable a smooth and reliable transition from offline to online RL. The key idea is to leverage an implicit behavioral model derived from offline data to provide a behavior-consistency signal during online fine-tuning. BAQ incorporates a dual-objective loss that (i) aligns the online policy toward the offline behavior when uncertainty is high, and (ii) gradually relaxes this constraint as more confident online experience is accumulated. This adaptive mechanism reduces error propagation from out-of-distribution estimates, stabilizes early online updates, and accelerates adaptation to new scenarios. Across standard benchmarks, BAQ consistently outperforms prior offline-to-online RL approaches, achieving faster recovery, improved robustness, and higher overall performance. Our results demonstrate that implicit behavior adaptation is a principled and practical solution for reliable real-world policy deployment.


**2503.12222 · Evaluation-Time Policy Switching for Offline Reinforcement Learning**

Offline reinforcement learning (RL) looks at learning how to optimally solve tasks using a fixed dataset of interactions from the environment. Many off-policy algorithms developed for online learning struggle in the offline setting as they tend to over-estimate the behaviour of out of distributions actions. Existing offline RL algorithms adapt off-policy algorithms, employing techniques such as constraining the policy or modifying the value function to achieve good performance on individual datasets but struggle to adapt to different tasks or datasets of different qualities without tuning hyper-parameters. We introduce a policy switching technique that dynamically combines the behaviour of a pure off-policy RL agent, for improving behaviour, and a behavioural cloning (BC) agent, for staying close to the data. We achieve this by using a combination of epistemic uncertainty, quantified by our RL model, and a metric for aleatoric uncertainty extracted from the dataset. We show empirically that our policy switching technique can outperform not only the individual algorithms used in the switching process but also compete with state-of-the-art methods on numerous benchmarks. Our use of epistemic uncertainty for policy switching also allows us to naturally extend our method to the domain of offline to online fine-tuning allowing our model to adapt quickly and safely from online data, either matching or exceeding the performance of current methods that typically require additional modification or hyper-parameter fine-tuning.


**2310.05723 · Planning to Go Out-of-Distribution in Offline-to-Online Reinforcement Learning**

Offline pretraining with a static dataset followed by online fine-tuning (offline-to-online, or OtO) is a paradigm well matched to a real-world RL deployment process. In this scenario, we aim to find the best-performing policy within a limited budget of online interactions. Previous work in the OtO setting has focused on correcting for bias introduced by the policy-constraint mechanisms of offline RL algorithms. Such constraints keep the learned policy close to the behavior policy that collected the dataset, but we show this can unnecessarily limit policy performance if the behavior policy is far from optimal. Instead, we forgo constraints and frame OtO RL as an exploration problem that aims to maximize the benefit of online data-collection. We first study the major online RL exploration methods based on intrinsic rewards and UCB in the OtO setting, showing that intrinsic rewards add training instability through reward-function modification, and UCB methods are myopic and it is unclear which learned-component's ensemble to use for action selection. We then introduce an algorithm for planning to go out-of-distribution (PTGOOD) that avoids these issues. PTGOOD uses a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy. By leveraging concepts from the Conditional Entropy Bottleneck, PTGOOD encourages data collected online to provide new information relevant to improving the final deployment policy without altering rewards. We show empirically in several continuous control tasks that PTGOOD significantly improves agent returns during online fine-tuning and avoids the suboptimal policy convergence that many of our baselines exhibit in several environments.


**2202.05607 · Online Decision Transformer**

Recent work has shown that offline reinforcement learning (RL) can be formulated as a sequence modeling problem (Chen et al., 2021; Janner et al., 2021) and solved via approaches similar to large-scale language modeling. However, any practical instantiation of RL also involves an online component, where policies pretrained on passive offline datasets are finetuned via taskspecific interactions with the environment. We propose Online Decision Transformers (ODT), an RL algorithm based on sequence modeling that blends offline pretraining with online finetuning in a unified framework. Our framework uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning. Empirically, we show that ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure.


**2412.06685 · Policy Agnostic RL: Offline RL and Online RL Fine-Tuning of Any Class and Backbone**

Recent advances in learning decision-making policies can largely be attributed to training expressive policy models, largely via imitation learning. While imitation learning discards non-expert data, reinforcement learning (RL) can still learn from suboptimal data. However, instantiating RL training of a new policy class often presents a different challenge: most deep RL machinery is co-developed with assumptions on the policy class and backbone, resulting in poor performance when the policy class changes. For instance, SAC utilizes a low-variance reparameterization policy gradient for Gaussian policies, but this is unstable for diffusion policies and intractable for autoregressive categorical policies. To address this issue, we develop an offline RL and online fine-tuning approach called policy-agnostic RL (PA-RL) that can effectively train multiple policy classes, with varying architectures and sizes. We build off the basic idea that a universal supervised learning loss can replace the policy improvement step in RL, as long as it is applied on "optimized" actions. To obtain these optimized actions, we first sample multiple actions from a base policy, and run global optimization (i.e., re-ranking multiple action samples using the Q-function) and local optimization (i.e., running gradient steps on an action sample) to maximize the critic on these candidates. PA-RL enables fine-tuning diffusion and transformer policies with either autoregressive tokens or continuous action outputs, at different sizes, entirely via actor-critic RL. Moreover, PA-RL improves the performance and sample-efficiency by up to 2 times compared to existing offline RL and online fine-tuning methods. We show the first result that successfully fine-tunes OpenVLA, a 7B generalist robot policy, autonomously with Cal-QL, an online RL fine-tuning algorithm, improving from 40% to 70% in the real world in 40 minutes.


**2401.03306 · MOTO: Offline Pre-training to Online Fine-tuning for Model-based Robot Learning**

We study the problem of offline pre-training and online fine-tuning for reinforcement learning from high-dimensional observations in the context of realistic robot tasks. Recent offline model-free approaches successfully use online fine-tuning to either improve the performance of the agent over the data collection policy or adapt to novel tasks. At the same time, model-based RL algorithms have achieved significant progress in sample efficiency and the complexity of the tasks they can solve, yet remain under-utilized in the fine-tuning setting. In this work, we argue that existing model-based offline RL methods are not suitable for offline-to-online fine-tuning in high-dimensional domains due to issues with distribution shifts, off-dynamics data, and non-stationary rewards. We propose an on-policy model-based method that can efficiently reuse prior data through model-based value expansion and policy regularization, while preventing model exploitation by controlling epistemic uncertainty. We find that our approach successfully solves tasks from the MetaWorld benchmark, as well as the Franka Kitchen robot manipulation environment completely from images. To the best of our knowledge, MOTO is the first method to solve this environment from pixels.


**2112.02845 · Offline Pre-trained Multi-Agent Decision Transformer: One Big Sequence Model Tackles All SMAC Tasks**

Offline reinforcement learning leverages previously-collected offline datasets to learn optimal policies with no necessity to access the real environment. Such a paradigm is also desirable for multi-agent reinforcement learning (MARL) tasks, given the increased interactions among agents and with the enviroment. Yet, in MARL, the paradigm of offline pre-training with online fine-tuning has not been studied, nor datasets or benchmarks for offline MARL research are available. In this paper, we facilitate the research by providing large-scale datasets, and use them to examine the usage of the Decision Transformer in the context of MARL. We investigate the generalisation of MARL offline pre-training in the following three aspects: 1) between single agents and multiple agents, 2) from offline pretraining to the online fine-tuning, and 3) to that of multiple downstream tasks with few-shot and zero-shot capabilities. We start by introducing the first offline MARL dataset with diverse quality levels based on the StarCraftII environment, and then propose the novel architecture of multi-agent decision transformer (MADT) for effective offline learning. MADT leverages transformer's modelling ability of sequence modelling and integrates it seamlessly with both offline and online MARL tasks. A crucial benefit of MADT is that it learns generalisable policies that can transfer between different types of agents under different task scenarios. On StarCraft II offline dataset, MADT outperforms the state-of-the-art offline RL baselines. When applied to online tasks, the pre-trained MADT significantly improves sample efficiency, and enjoys strong performance both few-short and zero-shot cases. To our best knowledge, this is the first work that studies and demonstrates the effectiveness of offline pre-trained models in terms of sample efficiency and generalisability enhancements in MARL.


**2110.10905 · Efficient Robotic Manipulation Through Offline-to-Online Reinforcement Learning and Goal-Aware State Information**

End-to-end learning robotic manipulation with high data efficiency is one of the key challenges in robotics. The latest methods that utilize human demonstration data and unsupervised representation learning has proven to be a promising direction to improve RL learning efficiency. The use of demonstration data also allows "warming-up" the RL policies using offline data with imitation learning or the recently emerged offline reinforcement learning algorithms. However, existing works often treat offline policy learning and online exploration as two separate processes, which are often accompanied by severe performance drop during the offline-to-online transition. Furthermore, many robotic manipulation tasks involve complex sub-task structures, which are very challenging to be solved in RL with sparse reward. In this work, we propose a unified offline-to-online RL framework that resolves the transition performance drop issue. Additionally, we introduce goal-aware state information to the RL agent, which can greatly reduce task complexity and accelerate policy learning. Combined with an advanced unsupervised representation learning module, our framework achieves great training efficiency and performance compared with the state-of-the-art methods in multiple robotic manipulation tasks.


未在候选池找到的引文 ID：set()

### Summary / Verification artifacts



```json
[
  {
    "step": 2,
    "agent": "summary.weak",
    "targets": [
      "2303.05479",
      "2310.05723",
      "2306.07541",
      "2511.03695",
      "2202.05607"
    ],
    "valid": true,
    "output": {
      "summaries": [
        {
          "paper_id": "2303.05479",
          "research_problem": "Existing offline RL methods tend to behave poorly during online fine-tuning, making it difficult to obtain a policy initialization from existing datasets that also enables fast online fine-tuning with limited interaction.",
          "core_method": "Calibrated Q-learning (Cal-QL), which learns a conservative value function initialization that underestimates the value of the learned policy from offline data while being calibrated at a reasonable scale.",
          "mechanism": "Calibration is defined as providing a lower bound on the true value function of the learned policy and an upper bound on the value of some other (suboptimal) reference policy, which may simply be the behavior policy. This property enables effective online fine-tuning by taking the benefits of offline initializations in online fine-tuning.",
          "contributions": [
            "Devises an approach for learning an effective initialization from offline data that also enables fast online fine-tuning capabilities.",
            "Defines calibration formally as providing a lower bound on the true value function of the learned policy and an upper bound on the value of some other (suboptimal) reference policy.",
            "Shows that offline RL algorithms that learn such calibrated value functions lead to effective online fine-tuning.",
            "Demonstrates that Cal-QL can be implemented on top of the conservative Q learning (CQL) for offline RL within a one-line code change."
          ],
          "reported_results": [
            "Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper."
          ],
          "limitations": [
            "The abstract does not report specific technical details about the implementation of the one-line code change on CQL.",
            "The abstract does not specify the exact nature of the 2/11 fine-tuning benchmark tasks where Cal-QL did not outperform state-of-the-art methods."
          ],
          "claims": [
            {
              "claim_id": "2303.05479-1",
              "paper_id": "2303.05479",
              "claim_type": "reported_fact",
              "claim": "Cal-QL learns a conservative value function initialization that underestimates the value of the learned policy from offline data, while also being calibrated, in the sense that the learned Q-values are at a reasonable scale.",
              "evidence_quote": "Our approach, calibrated Q-learning (Cal-QL), accomplishes this by learning a conservative value function initialization that underestimates the value of the learned policy from offline data, while also being calibrated, in the sense that the learned Q-values are at a reasonable scale."
            },
            {
              "claim_id": "2303.05479-2",
              "paper_id": "2303.05479",
              "claim_type": "reported_fact",
              "claim": "Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper.",
              "evidence_quote": "Empirically, Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper."
            }
          ]
        },
        {
          "paper_id": "2310.05723",
          "research_problem": "Previous work in the offline-to-online (OtO) setting has focused on correcting for bias introduced by the policy-constraint mechanisms of offline RL algorithms, which can unnecessarily limit policy performance if the behavior policy is far from optimal.",
          "core_method": "Planning to go out-of-distribution (PTGOOD), an algorithm that uses a non-myopic planning procedure to target exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy.",
          "mechanism": "PTGOOD leverages concepts from the Conditional Entropy Bottleneck to encourage data collected online to provide new information relevant to improving the final deployment policy without altering rewards. It avoids issues with intrinsic rewards (which add training instability through reward-function modification) and UCB methods (which are myopic and it is unclear which learned-component's ensemble to use for action selection).",
          "contributions": [
            "Forgoes constraints and frames OtO RL as an exploration problem that aims to maximize the benefit of online data-collection.",
            "Studies the major online RL exploration methods based on intrinsic rewards and UCB in the OtO setting, showing that intrinsic rewards add training instability through reward-function modification, and UCB methods are myopic and it is unclear which learned-component's ensemble to use for action selection.",
            "Introduces an algorithm for planning to go out-of-distribution (PTGOOD) that avoids these issues.",
            "Uses a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy."
          ],
          "reported_results": [
            "PTGOOD significantly improves agent returns during online fine-tuning and avoids the suboptimal policy convergence that many of our baselines exhibit in several environments."
          ],
          "limitations": [
            "The abstract does not report specific technical details about the implementation of the Conditional Entropy Bottleneck concepts in PTGOOD.",
            "The abstract does not specify the exact number of continuous control tasks or the specific environments where PTGOOD was evaluated."
          ],
          "claims": [
            {
              "claim_id": "2310.05723-1",
              "paper_id": "2310.05723",
              "claim_type": "reported_fact",
              "claim": "PTGOOD uses a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy.",
              "evidence_quote": "PTGOOD uses a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy."
            },
            {
              "claim_id": "2310.05723-2",
              "paper_id": "2310.05723",
              "claim_type": "reported_fact",
              "claim": "PTGOOD significantly improves agent returns during online fine-tuning and avoids the suboptimal policy convergence that many of our baselines exhibit in several environments.",
              "evidence_quote": "We show empirically in several continuous control tasks that PTGOOD significantly improves agent returns during online fine-tuning and avoids the suboptimal policy convergence that many of our baselines exhibit in several environments."
            }
          ]
        },
        {
          "paper_id": "2306.07541",
          "research_problem": "Offline-to-online RL can be challenging due to two main challenges: constrained exploratory behavior and state-action distribution shift.",
          "core_method": "Simple Unified uNcertainty-Guided (SUNG) framework, which unifies the solution to both challenges with the tool of uncertainty.",
          "mechanism": "SUNG quantifies uncertainty via a VAE-based state-action visitation density estimator. To facilitate efficient exploration, SUNG presents a practical optimistic exploration strategy to select informative actions with both high value and high uncertainty. Moreover, SUNG develops an adaptive exploitation method by applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples to smoothly bridge offline and online stages.",
          "contributions": [
            "Proposes a Simple Unified uNcertainty-Guided (SUNG) framework, which naturally unifies the solution to both challenges with the tool of uncertainty.",
            "Quantifies uncertainty via a VAE-based state-action visitation density estimator.",
            "Presents a practical optimistic exploration strategy to select informative actions with both high value and high uncertainty.",
            "Develops an adaptive exploitation method by applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples to smoothly bridge offline and online stages."
          ],
          "reported_results": [
            "SUNG achieves state-of-the-art online finetuning performance when combined with different offline RL methods, across various environments and datasets in D4RL benchmark."
          ],
          "limitations": [
            "The abstract does not report specific technical details about the VAE-based state-action visitation density estimator.",
            "The abstract does not specify the exact number of environments and datasets in the D4RL benchmark where SUNG was evaluated."
          ],
          "claims": [
            {
              "claim_id": "2306.07541-1",
              "paper_id": "2306.07541",
              "claim_type": "reported_fact",
              "claim": "SUNG quantifies uncertainty via a VAE-based state-action visitation density estimator.",
              "evidence_quote": "Specifically, SUNG quantifies uncertainty via a VAE-based state-action visitation density estimator."
            },
            {
              "claim_id": "2306.07541-2",
              "paper_id": "2306.07541",
              "claim_type": "reported_fact",
              "claim": "SUNG achieves state-of-the-art online finetuning performance when combined with different offline RL methods, across various environments and datasets in D4RL benchmark.",
              "evidence_quote": "SUNG achieves state-of-the-art online finetuning performance when combined with different offline RL methods, across various environments and datasets in D4RL benchmark."
            }
          ]
        },
        {
          "paper_id": "2511.03695",
          "research_problem": "Policies learned offline often struggle when deployed in dynamic environments due to distributional shift and unreliable value estimates on unseen state-action pairs.",
          "core_method": "Behavior-Adaptive Q-Learning (BAQ), a framework designed to enable a smooth and reliable transition from offline to online RL.",
          "mechanism": "BAQ leverages an implicit behavioral model derived from offline data to provide a behavior-consistency signal during online fine-tuning. It incorporates a dual-objective loss that (i) aligns the online policy toward the offline behavior when uncertainty is high, and (ii) gradually relaxes this constraint as more confident online experience is accumulated. This adaptive mechanism reduces error propagation from out-of-distribution estimates, stabilizes early online updates, and accelerates adaptation to new scenarios.",
          "contributions": [
            "Introduces Behavior-Adaptive Q-Learning (BAQ), a framework designed to enable a smooth and reliable transition from offline to online RL.",
            "Leverages an implicit behavioral model derived from offline data to provide a behavior-consistency signal during online fine-tuning.",
            "Incorporates a dual-objective loss that (i) aligns the online policy toward the offline behavior when uncertainty is high, and (ii) gradually relaxes this constraint as more confident online experience is accumulated.",
            "Demonstrates that implicit behavior adaptation is a principled and practical solution for reliable real-world policy deployment."
          ],
          "reported_results": [
            "BAQ consistently outperforms prior offline-to-online RL approaches, achieving faster recovery, improved robustness, and higher overall performance."
          ],
          "limitations": [
            "The abstract does not report specific technical details about the implicit behavioral model derived from offline data.",
            "The abstract does not specify the exact standard benchmarks where BAQ was evaluated."
          ],
          "claims": [
            {
              "claim_id": "2511.03695-1",
              "paper_id": "2511.03695",
              "claim_type": "reported_fact",
              "claim": "BAQ incorporates a dual-objective loss that (i) aligns the online policy toward the offline behavior when uncertainty is high, and (ii) gradually relaxes this constraint as more confident online experience is accumulated.",
              "evidence_quote": "BAQ incorporates a dual-objective loss that (i) aligns the online policy toward the offline behavior when uncertainty is high, and (ii) gradually relaxes this constraint as more confident online experience is accumulated."
            },
            {
              "claim_id": "2511.03695-2",
              "paper_id": "2511.03695",
              "claim_type": "reported_fact",
              "claim": "BAQ consistently outperforms prior offline-to-online RL approaches, achieving faster recovery, improved robustness, and higher overall performance.",
              "evidence_quote": "Across standard benchmarks, BAQ consistently outperforms prior offline-to-online RL approaches, achieving faster recovery, improved robustness, and higher overall performance."
            }
          ]
        },
        {
          "paper_id": "2202.05607",
          "research_problem": "Any practical instantiation of RL also involves an online component, where policies pretrained on passive offline datasets are finetuned via task-specific interactions with the environment.",
          "core_method": "Online Decision Transformers (ODT), an RL algorithm based on sequence modeling that blends offline pretraining with online finetuning in a unified framework.",
          "mechanism": "ODT uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning.",
          "contributions": [
            "Proposes Online Decision Transformers (ODT), an RL algorithm based on sequence modeling that blends offline pretraining with online finetuning in a unified framework.",
            "Uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning.",
            "Shows that ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure."
          ],
          "reported_results": [
            "ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure."
          ],
          "limitations": [
            "The abstract does not report specific technical details about the sequence-level entropy regularizers.",
            "The abstract does not specify the exact number of tasks or environments in the D4RL benchmark where ODT was evaluated."
          ],
          "claims": [
            {
              "claim_id": "2202.05607-1",
              "paper_id": "2202.05607",
              "claim_type": "reported_fact",
              "claim": "ODT uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning.",
              "evidence_quote": "Our framework uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning."
            },
            {
              "claim_id": "2202.05607-2",
              "paper_id": "2202.05607",
              "claim_type": "reported_fact",
              "claim": "ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure.",
              "evidence_quote": "Empirically, we show that ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure."
            }
          ]
        }
      ]
    },
    "error": null
  },
  {
    "step": 3,
    "agent": "verification.strong",
    "targets": [
      "2303.05479",
      "2310.05723",
      "2306.07541",
      "2511.03695",
      "2202.05607"
    ],
    "valid": true,
    "output": {
      "target_id": "group-d2d2265e6d9f",
      "target_version": 1,
      "target_type": "summary",
      "passed": true,
      "issues": []
    },
    "error": null
  },
  {
    "step": 6,
    "agent": "summary.strong",
    "targets": [
      "2412.06685",
      "2110.10905",
      "2401.03306",
      "2502.02538",
      "2506.21427"
    ],
    "valid": true,
    "output": {
      "summaries": [
        {
          "paper_id": "2412.06685",
          "research_problem": "Most deep RL machinery is co-developed with assumptions about the policy class and backbone, which causes poor performance when the policy class changes. The paper targets offline RL and online fine-tuning across multiple policy classes, architectures, and sizes.",
          "core_method": "Policy-agnostic RL (PA-RL), which replaces the policy improvement step with a universal supervised learning loss applied to optimized actions.",
          "mechanism": "PA-RL samples multiple actions from a base policy, applies global optimization by re-ranking samples with the Q-function, and applies local optimization by taking gradient steps on action samples to maximize the critic. The resulting optimized actions are used with a supervised learning loss, allowing actor-critic RL to train diffusion and transformer policies, including autoregressive-token and continuous-output variants.",
          "contributions": [
            "Introduces policy-agnostic RL (PA-RL) for offline RL and online fine-tuning of multiple policy classes with varying architectures and sizes.",
            "Uses global and local action optimization to obtain optimized actions for a supervised policy-improvement loss.",
            "Enables fine-tuning of diffusion and transformer policies with either autoregressive tokens or continuous action outputs, at different sizes, entirely via actor-critic RL.",
            "Reports autonomous real-world fine-tuning of OpenVLA, a 7B generalist robot policy, with Cal-QL."
          ],
          "reported_results": [
            "PA-RL improves performance and sample-efficiency by up to 2 times compared to existing offline RL and online fine-tuning methods.",
            "The authors report the first result that successfully fine-tunes OpenVLA, a 7B generalist robot policy, autonomously with Cal-QL, improving from 40% to 70% in the real world in 40 minutes."
          ],
          "limitations": [
            "The abstract does not report limitations of PA-RL or detailed experimental conditions for the reported comparisons."
          ],
          "claims": [
            {
              "claim_id": "2412.06685-C1",
              "paper_id": "2412.06685",
              "claim_type": "method",
              "claim": "PA-RL is an offline RL and online fine-tuning approach designed to train multiple policy classes with varying architectures and sizes.",
              "evidence_quote": "To address this issue, we develop an offline RL and online fine-tuning approach called policy-agnostic RL (PA-RL) that can effectively train multiple policy classes, with varying architectures and sizes."
            },
            {
              "claim_id": "2412.06685-C2",
              "paper_id": "2412.06685",
              "claim_type": "reported_result",
              "claim": "PA-RL is reported to improve performance and sample efficiency by up to 2 times relative to existing offline RL and online fine-tuning methods.",
              "evidence_quote": "PA-RL improves the performance and sample-efficiency by up to 2 times compared to existing offline RL and online fine-tuning methods."
            }
          ]
        },
        {
          "paper_id": "2110.10905",
          "research_problem": "Data-efficient end-to-end robotic manipulation remains challenging. Existing work often treats offline policy learning and online exploration as separate processes, with severe performance drop during the offline-to-online transition, and many manipulation tasks have complex sub-task structures that are difficult to solve with sparse rewards.",
          "core_method": "A unified offline-to-online RL framework that addresses transition performance drop, augmented with goal-aware state information and an unsupervised representation learning module.",
          "mechanism": "The framework unifies offline policy learning and online exploration rather than treating them as separate processes. It adds goal-aware state information to the RL agent to reduce task complexity and accelerate policy learning, and combines this with an advanced unsupervised representation learning module.",
          "contributions": [
            "Proposes a unified offline-to-online RL framework intended to resolve the transition performance drop issue.",
            "Introduces goal-aware state information to reduce task complexity and accelerate policy learning.",
            "Combines the framework with an advanced unsupervised representation learning module.",
            "Reports improved training efficiency and performance relative to state-of-the-art methods in multiple robotic manipulation tasks."
          ],
          "reported_results": [
            "The framework achieves great training efficiency and performance compared with state-of-the-art methods in multiple robotic manipulation tasks.",
            "The abstract reports qualitative comparative gains but does not provide numerical results or name the specific tasks."
          ],
          "limitations": [
            "The abstract does not report limitations, quantitative results, or the specific robotic manipulation tasks used."
          ],
          "claims": [
            {
              "claim_id": "2110.10905-C1",
              "paper_id": "2110.10905",
              "claim_type": "method",
              "claim": "The paper proposes a unified offline-to-online RL framework aimed at resolving the performance drop during transition.",
              "evidence_quote": "we propose a unified offline-to-online RL framework that resolves the transition performance drop issue."
            },
            {
              "claim_id": "2110.10905-C2",
              "paper_id": "2110.10905",
              "claim_type": "reported_result",
              "claim": "The framework is reported to achieve high training efficiency and performance relative to state-of-the-art methods in multiple robotic manipulation tasks.",
              "evidence_quote": "our framework achieves great training efficiency and performance compared with the state-of-the-art methods in multiple robotic manipulation tasks."
            }
          ]
        },
        {
          "paper_id": "2401.03306",
          "research_problem": "The paper studies offline pre-training and online fine-tuning for reinforcement learning from high-dimensional observations in realistic robot tasks. It argues that existing model-based offline RL methods are unsuitable for offline-to-online fine-tuning in high-dimensional domains because of distribution shifts, off-dynamics data, and non-stationary rewards.",
          "core_method": "MOTO, an on-policy model-based method for offline pre-training and online fine-tuning.",
          "mechanism": "MOTO reuses prior data through model-based value expansion and policy regularization, while preventing model exploitation by controlling epistemic uncertainty.",
          "contributions": [
            "Proposes an on-policy model-based method for offline pre-training and online fine-tuning from high-dimensional observations.",
            "Reuses prior data through model-based value expansion and policy regularization.",
            "Controls epistemic uncertainty to prevent model exploitation.",
            "Solves tasks from MetaWorld and the Franka Kitchen robot manipulation environment from images."
          ],
          "reported_results": [
            "MOTO successfully solves tasks from the MetaWorld benchmark and the Franka Kitchen robot manipulation environment completely from images.",
            "The authors state that MOTO is the first method to solve the Franka Kitchen environment from pixels."
          ],
          "limitations": [
            "The abstract identifies distribution shifts, off-dynamics data, and non-stationary rewards as obstacles for existing model-based offline RL methods, but it does not report limitations of MOTO itself or quantitative comparisons."
          ],
          "claims": [
            {
              "claim_id": "2401.03306-C1",
              "paper_id": "2401.03306",
              "claim_type": "method",
              "claim": "MOTO is an on-policy model-based method that reuses prior data via model-based value expansion and policy regularization while controlling epistemic uncertainty to prevent model exploitation.",
              "evidence_quote": "We propose an on-policy model-based method that can efficiently reuse prior data through model-based value expansion and policy regularization, while preventing model exploitation by controlling epistemic uncertainty."
            },
            {
              "claim_id": "2401.03306-C2",
              "paper_id": "2401.03306",
              "claim_type": "contribution",
              "claim": "The authors claim MOTO is the first method to solve the Franka Kitchen environment from pixels.",
              "evidence_quote": "To the best of our knowledge, MOTO is the first method to solve this environment from pixels."
            }
          ]
        },
        {
          "paper_id": "2502.02538",
          "research_problem": "Training a flow policy with RL is difficult because action generation is iterative. The paper aims to avoid unstable recursive backpropagation and costly iterative action generation at test time while retaining most of the expressivity of flow policies.",
          "core_method": "Flow Q-learning (FQL), an offline RL method that leverages an expressive flow-matching policy to model complex action distributions.",
          "mechanism": "Instead of directly guiding an iterative flow policy to maximize values, FQL trains an expressive one-step policy with RL. This avoids unstable recursive backpropagation and eliminates costly iterative action generation at test time, while mostly maintaining expressivity.",
          "contributions": [
            "Introduces FQL, an offline RL method using a flow-matching policy to model arbitrarily complex action distributions.",
            "Trains an expressive one-step policy with RL rather than directly guiding an iterative flow policy to maximize values.",
            "Avoids unstable recursive backpropagation and costly iterative action generation at test time.",
            "Reports strong performance across 73 OGBench and D4RL tasks in offline RL and offline-to-online RL."
          ],
          "reported_results": [
            "FQL leads to strong performance across 73 challenging state- and pixel-based OGBench and D4RL tasks in offline RL and offline-to-online RL.",
            "The abstract does not report numerical scores or per-task comparisons."
          ],
          "limitations": [
            "The abstract does not report limitations of FQL or detailed experimental conditions."
          ],
          "claims": [
            {
              "claim_id": "2502.02538-C1",
              "paper_id": "2502.02538",
              "claim_type": "method",
              "claim": "FQL trains an expressive one-step policy with RL instead of directly guiding an iterative flow policy to maximize values.",
              "evidence_quote": "We address this challenge by training an expressive one-step policy with RL, rather than directly guiding an iterative flow policy to maximize values."
            },
            {
              "claim_id": "2502.02538-C2",
              "paper_id": "2502.02538",
              "claim_type": "reported_result",
              "claim": "FQL is reported to achieve strong performance across 73 state- and pixel-based OGBench and D4RL tasks in offline and offline-to-online RL.",
              "evidence_quote": "We experimentally show that FQL leads to strong performance across 73 challenging state- and pixel-based OGBench and D4RL tasks in offline RL and offline-to-online RL."
            }
          ]
        },
        {
          "paper_id": "2506.21427",
          "research_problem": "Generative policies such as diffusion and flow-matching capture rich, multimodal action distributions for offline RL, but their iterative sampling introduces high inference costs and training instability due to gradient propagation across sampling steps.",
          "core_method": "The Single-Step Completion Policy (SSCP), a generative policy trained with an augmented flow-matching objective to predict direct completion vectors from intermediate flow samples.",
          "mechanism": "SSCP predicts direct completion vectors from intermediate flow samples, enabling accurate one-shot action generation. Within an off-policy actor-critic framework it avoids long backpropagation chains, combining generative expressiveness with the training and inference efficiency of unimodal policies. It is further extended to goal-conditioned RL so that flat policies can exploit subgoal structures without explicit hierarchical inference.",
          "contributions": [
            "Proposes SSCP, a generative policy trained with an augmented flow-matching objective for one-shot action generation.",
            "Integrates SSCP into an off-policy actor-critic framework without requiring long backpropagation chains.",
            "Scales the method to offline, offline-to-online, and online RL settings.",
            "Extends SSCP to goal-conditioned RL to exploit subgoal structures without explicit hierarchical inference."
          ],
          "reported_results": [
            "SSCP is reported to offer substantial gains in speed and adaptability over diffusion-based baselines.",
            "SSCP achieves strong results across standard offline RL and behavior cloning benchmarks.",
            "The abstract does not report numerical values for these gains."
          ],
          "limitations": [
            "The abstract does not report limitations of SSCP or the specific benchmarks and conditions behind the reported gains."
          ],
          "claims": [
            {
              "claim_id": "2506.21427-C1",
              "paper_id": "2506.21427",
              "claim_type": "method",
              "claim": "SSCP is a generative policy trained with an augmented flow-matching objective that predicts direct completion vectors from intermediate flow samples for one-shot action generation.",
              "evidence_quote": "We propose the Single-Step Completion Policy (SSCP), a generative policy trained with an augmented flow-matching objective to predict direct completion vectors from intermediate flow samples, enabling accurate, one-shot action generation."
            },
            {
              "claim_id": "2506.21427-C2",
              "paper_id": "2506.21427",
              "claim_type": "reported_result",
              "claim": "The method is reported to scale to offline, offline-to-online, and online RL settings with substantial speed and adaptability gains over diffusion-based baselines.",
              "evidence_quote": "Our method scales effectively to offline, offline-to-online, and online RL settings, offering substantial gains in speed and adaptability over diffusion-based baselines."
            }
          ]
        }
      ]
    },
    "error": null
  },
  {
    "step": 7,
    "agent": "summary.strong",
    "targets": [
      "2303.14716",
      "2503.12222",
      "2202.06239",
      "2112.02845",
      "2408.08441"
    ],
    "valid": true,
    "output": {
      "summaries": [
        {
          "paper_id": "2303.14716",
          "research_problem": "Offline reinforcement learning agents must learn from fixed datasets without environment interaction, while preventing errors in value estimates from compounding and collapsing learning; ensemble-based uncertainty estimation helps, but large ensembles impose significant computational overhead.",
          "core_method": "Incorporates behavioural cloning into policy updates as a policy constraint and examines the balance between the level of constraint and ensemble size in uncertainty-based offline reinforcement learning.",
          "mechanism": "Behavioural cloning in policy updates acts as a policy constraint that regulates uncertainty, so a smaller ensemble can provide sufficient penalisation; the approach is also used to support online fine tuning.",
          "contributions": [
            "Examines policy constraints as a mechanism for regulating uncertainty and the balance between constraint level and ensemble size.",
            "Shows that incorporating behavioural cloning into policy updates permits sufficient penalisation with a much smaller ensemble.",
            "Demonstrates stable online fine tuning while avoiding severe performance drops."
          ],
          "reported_results": [
            "Reports that sufficient penalisation can be achieved with a much smaller ensemble size, substantially reducing computational demand while retaining state-of-the-art performance on benchmarking tasks.",
            "Reports that the approach can facilitate stable online fine tuning, allowing continued policy improvement while avoiding severe performance drops.",
            "No numerical results are reported in the abstract."
          ],
          "limitations": [],
          "claims": [
            {
              "claim_id": "2303.14716-C1",
              "paper_id": "2303.14716",
              "claim_type": "reported_finding",
              "claim": "Incorporating behavioural cloning into policy updates allows sufficient penalisation with a much smaller ensemble size.",
              "evidence_quote": "By incorporating behavioural cloning into policy updates, we show empirically that sufficient penalisation can be achieved with a much smaller ensemble size"
            },
            {
              "claim_id": "2303.14716-C2",
              "paper_id": "2303.14716",
              "claim_type": "reported_finding",
              "claim": "The approach can facilitate stable online fine tuning while avoiding severe performance drops.",
              "evidence_quote": "we show how such an approach can facilitate stable online fine tuning, allowing for continued policy improvement while avoiding severe performance drops."
            }
          ]
        },
        {
          "paper_id": "2503.12222",
          "research_problem": "Offline reinforcement learning algorithms must avoid over-estimating out-of-distribution actions, and existing algorithms often struggle to adapt across different tasks or datasets of different qualities without hyper-parameter tuning.",
          "core_method": "Evaluation-time policy switching that dynamically combines a pure off-policy reinforcement learning agent and a behavioural cloning agent, using epistemic uncertainty quantified by the RL model and a dataset-derived metric of aleatoric uncertainty.",
          "mechanism": "The switching technique combines RL behaviour for improvement with behavioural cloning for staying close to the data; uncertainty signals control the switch and also support offline-to-online fine-tuning.",
          "contributions": [
            "Introduces an evaluation-time policy switching technique between off-policy RL and behavioural cloning.",
            "Uses epistemic uncertainty from the RL model and aleatoric uncertainty from the dataset to drive switching.",
            "Reports empirical benchmark competitiveness and a natural extension to offline-to-online fine-tuning."
          ],
          "reported_results": [
            "Reports that policy switching can outperform the individual algorithms used in the switching process and compete with state-of-the-art methods on numerous benchmarks.",
            "Reports that the use of epistemic uncertainty for policy switching naturally extends the method to offline-to-online fine-tuning, adapting quickly and safely from online data and either matching or exceeding current methods that typically require additional modification or hyper-parameter fine-tuning.",
            "No numerical values are reported in the abstract."
          ],
          "limitations": [],
          "claims": [
            {
              "claim_id": "2503.12222-C1",
              "paper_id": "2503.12222",
              "claim_type": "method",
              "claim": "Policy switching dynamically combines a pure off-policy RL agent and a behavioural cloning agent.",
              "evidence_quote": "We introduce a policy switching technique that dynamically combines the behaviour of a pure off-policy RL agent, for improving behaviour, and a behavioural cloning (BC) agent, for staying close to the data."
            },
            {
              "claim_id": "2503.12222-C2",
              "paper_id": "2503.12222",
              "claim_type": "method",
              "claim": "The method extends naturally to offline-to-online fine-tuning and adapts quickly and safely from online data.",
              "evidence_quote": "Our use of epistemic uncertainty for policy switching also allows us to naturally extend our method to the domain of offline to online fine-tuning allowing our model to adapt quickly and safely from online data"
            }
          ]
        },
        {
          "paper_id": "2202.06239",
          "research_problem": "Existing policy constraint methods for offline reinforcement learning use parameterization or regularization that can add inference cost, fail to take full advantage of online methods, or fail to effectively avoid out-of-distribution actions because they may mismatch the density-based definition of the support set.",
          "core_method": "Supported Policy Optimization (SPOT), a density-based support constraint method that uses a VAE-based density estimator to explicitly model the behaviour policy support set and adds a pluggable density-based regularization term to off-the-shelf off-policy RL algorithms.",
          "mechanism": "The VAE explicitly models the support set of the behaviour policy, and the density-based regularizer is inserted non-intrusively into off-policy RL updates; the pluggable design also permits online fine-tuning from offline pretrained models.",
          "contributions": [
            "Derives SPOT from a theoretical formalization of the density-based support constraint.",
            "Uses a VAE-based density estimator to explicitly model the behaviour policy support set.",
            "Introduces a simple density-based regularization term that plugs non-intrusively into off-policy RL algorithms.",
            "Reports state-of-the-art offline RL benchmark performance and seamless online fine-tuning."
          ],
          "reported_results": [
            "Reports state-of-the-art performance on standard benchmarks for offline reinforcement learning.",
            "Reports that offline pretrained SPOT models can be applied to perform online fine-tuning seamlessly because of the pluggable design.",
            "No numerical values are reported in the abstract."
          ],
          "limitations": [],
          "claims": [
            {
              "claim_id": "2202.06239-C1",
              "paper_id": "2202.06239",
              "claim_type": "method",
              "claim": "SPOT uses a VAE-based density estimator to explicitly model the behaviour policy's support set.",
              "evidence_quote": "SPOT adopts a VAE-based density estimator to explicitly model the support set of behavior policy"
            },
            {
              "claim_id": "2202.06239-C2",
              "paper_id": "2202.06239",
              "claim_type": "reported_finding",
              "claim": "SPOT's pluggable design allows offline pretrained models to be applied to online fine-tuning seamlessly.",
              "evidence_quote": "Benefiting from the pluggable design, offline pretrained models from SPOT can also be applied to perform online fine-tuning seamlessly."
            }
          ]
        },
        {
          "paper_id": "2112.02845",
          "research_problem": "Offline pre-training with online fine-tuning has not been studied in multi-agent reinforcement learning, and datasets or benchmarks for offline MARL research are unavailable.",
          "core_method": "Introduces a large-scale StarCraft II offline MARL dataset with diverse quality levels and proposes the Multi-Agent Decision Transformer (MADT), which uses transformer sequence modelling for offline and online MARL tasks.",
          "mechanism": "MADT leverages transformer sequence modelling to integrate offline pre-training with online MARL tasks, enabling transfer across different agent types and task scenarios and supporting few-shot and zero-shot downstream performance.",
          "contributions": [
            "Introduces the first offline MARL dataset with diverse quality levels based on StarCraft II.",
            "Proposes Multi-Agent Decision Transformer (MADT) for offline MARL.",
            "Studies generalization between single and multiple agents, from offline pretraining to online fine-tuning, and on multiple downstream tasks with few-shot and zero-shot capabilities.",
            "Demonstrates that offline pretrained models improve sample efficiency and generalizability in MARL."
          ],
          "reported_results": [
            "Reports that MADT outperforms state-of-the-art offline RL baselines on the StarCraft II offline dataset.",
            "Reports that when applied to online tasks, pre-trained MADT significantly improves sample efficiency and has strong performance in few-shot and zero-shot cases.",
            "Reports that MADT learns generalisable policies that can transfer between different types of agents under different task scenarios.",
            "No numerical values are reported in the abstract."
          ],
          "limitations": [],
          "claims": [
            {
              "claim_id": "2112.02845-C1",
              "paper_id": "2112.02845",
              "claim_type": "reported_finding",
              "claim": "MADT outperforms state-of-the-art offline RL baselines on the StarCraft II offline dataset.",
              "evidence_quote": "On StarCraft II offline dataset, MADT outperforms the state-of-the-art offline RL baselines."
            },
            {
              "claim_id": "2112.02845-C2",
              "paper_id": "2112.02845",
              "claim_type": "reported_finding",
              "claim": "Pre-trained MADT significantly improves sample efficiency when applied to online tasks.",
              "evidence_quote": "When applied to online tasks, the pre-trained MADT significantly improves sample efficiency"
            }
          ]
        },
        {
          "paper_id": "2408.08441",
          "research_problem": "Progress in offline reinforcement learning requires effective and challenging benchmarks that reflect realistic tasks, provide a range of task difficulties, cover domain and data challenges, and support evaluation of offline RL and online fine-tuning; widely used datasets are increasingly saturating and may fail to reflect realistic tasks.",
          "core_method": "D5RL, a new offline RL benchmark focused on realistic simulations of robotic manipulation and locomotion environments based on models of real-world robotic systems, with diverse data sources including scripted data and human teleoperated play-style data.",
          "mechanism": "The benchmark covers state-based and image-based domains and supports both offline RL and online fine-tuning evaluation, with some tasks specifically designed to require both pre-training and fine-tuning.",
          "contributions": [
            "Proposes D5RL, a new offline RL benchmark with realistic robotic manipulation and locomotion simulations.",
            "Includes diverse data sources such as scripted data and human teleoperated play-style data.",
            "Covers state-based and image-based domains and supports offline RL and online fine-tuning evaluation.",
            "Designs some tasks specifically to require both pre-training and fine-tuning."
          ],
          "reported_results": [
            "Reports the design and coverage of the D5RL benchmark, including realistic robotic simulation environments, diverse data sources, state- and image-based domains, and support for offline RL and online fine-tuning evaluation.",
            "Reports that some tasks are specifically designed to require both pre-training and fine-tuning.",
            "The abstract does not report quantitative results."
          ],
          "limitations": [],
          "claims": [
            {
              "claim_id": "2408.08441-C1",
              "paper_id": "2408.08441",
              "claim_type": "method",
              "claim": "D5RL is a new offline RL benchmark focused on realistic simulations of robotic manipulation and locomotion.",
              "evidence_quote": "We propose a new benchmark for offline RL that focuses on realistic simulations of robotic manipulation and locomotion environments"
            },
            {
              "claim_id": "2408.08441-C2",
              "paper_id": "2408.08441",
              "claim_type": "method",
              "claim": "D5RL supports both offline RL and online fine-tuning evaluation, and some tasks require both pre-training and fine-tuning.",
              "evidence_quote": "Our proposed benchmark covers state-based and image-based domains, and supports both offline RL and online fine-tuning evaluation, with some of the tasks specifically designed to require both pre-training and fine-tuning."
            }
          ]
        }
      ]
    },
    "error": null
  },
  {
    "step": 9,
    "agent": "verification.strong",
    "targets": [
      "review"
    ],
    "valid": true,
    "output": {
      "target_id": "review",
      "target_version": 1,
      "target_type": "review",
      "passed": false,
      "issues": [
        {
          "kind": "requirement_violation",
          "severity": "major",
          "description": "The review body is 1292 words, 58 words below the stated minimum of 1350 (target ~1500). The supplied compliance check reports word_count_ok=false and words_below_min=58. Citation count (11) and the citation set are within the required 10-15 range, so length is the only failing requirement.",
          "source_evidence": "checks: {\"words\": 1292, \"word_count_ok\": false, \"words_below_min\": 58, \"citation_count\": 11, \"citations_ok\": true}; requirements: {\"target_words\": 1500, \"min_words\": 1350, \"max_words\": 1650}.",
          "suggested_fix": "Expand the method-family and boundary-case sections by roughly 100-200 words using only abstract-supported material, e.g. FQL's evaluation on '73 challenging state- and pixel-based OGBench and D4RL tasks in offline RL and offline-to-online RL', PA-RL's reported improvement 'from 40% to 70% in the real world in 40 minutes' and 'up to 2 times' gain, and MOTO's reported solving of 'tasks from the MetaWorld benchmark, as well as the Franka Kitchen robot manipulation environment completely from images'. Do not add claims beyond the abstracts."
        },
        {
          "kind": "unsupported_claim",
          "severity": "major",
          "description": "SPOT is placed in the 'Value Calibration and Conservative Initialization' family, whose stated basis is 'value function properties'. The SPOT abstract describes a support-set/policy-constraint mechanism (VAE density estimator plus a density-based regularization term), not value calibration or conservative value initialization. The placement is also internally inconsistent: the review assigns SUNG's essentially identical 'VAE-based state-action visitation density estimator' to the uncertainty-guided family, while SPOT's VAE density estimator is used to justify a value-calibration placement.",
          "source_evidence": "SPOT abstract: 'SPOT adopts a VAE-based density estimator to explicitly model the support set of behavior policy and presents a simple but effective density-based regularization term, which can be plugged non-intrusively into off-the-shelf off-policy RL algorithms.' No calibration property, lower/upper value bound, or value-scale argument is reported (contrast Cal-QL: 'providing a lower bound on the true value function of the learned policy and an upper bound on the value of some other (suboptimal) reference policy').",
          "suggested_fix": "Move SPOT to a support-constraint/policy-regularization family (or add such a family) and describe its mechanism as a density-based support constraint with a pluggable regularizer that 'can also be applied to perform online fine-tuning seamlessly'; keep the value-calibration family limited to methods whose abstracts state a calibration or conservative value-scale property (Cal-QL)."
        },
        {
          "kind": "unsupported_claim",
          "severity": "major",
          "description": "MOTO is classified under 'Policy Architecture and Representation Learning', a family the review defines as 'modifies the policy class or representation to facilitate transfer and fine-tuning'. The MOTO abstract describes a model-based, on-policy method that reuses data through model-based value expansion and policy regularization while controlling epistemic uncertainty. Nothing in the abstract reports a policy-class or representation modification, so the family assignment is not supported by the cited evidence.",
          "source_evidence": "MOTO abstract: 'We propose an on-policy model-based method that can efficiently reuse prior data through model-based value expansion and policy regularization, while preventing model exploitation by controlling epistemic uncertainty.' No statement about changing the policy class, action representation, or representation learning appears in the abstract.",
          "suggested_fix": "Reclassify MOTO under a model-based/data-reuse category (or under uncertainty-controlled model exploitation), or broaden the third family's definition and explicitly justify why model-based value expansion is the primary bridging mechanism; alternatively treat MOTO as a boundary case and state that its mechanism is model-based reuse plus epistemic-uncertainty control, not policy architecture."
        },
        {
          "kind": "unsupported_claim",
          "severity": "major",
          "description": "PTGOOD is placed in the 'Uncertainty-Guided Exploration and Adaptation' family, defined in the review as using 'explicit uncertainty estimates to guide exploration and adaptively blend offline and online objectives'. The PTGOOD abstract reports neither uncertainty quantification nor adaptive blending of offline/online objectives; it reports non-myopic planning with a Conditional Entropy Bottleneck objective and explicitly forgoes policy constraints.",
          "source_evidence": "PTGOOD abstract: 'Instead, we forgo constraints and frame OtO RL as an exploration problem... PTGOOD uses a non-myopic planning procedure that targets exploration in relatively high-reward regions of the state-action space unlikely to be visited by the behavior policy. By leveraging concepts from the Conditional Entropy Bottleneck, PTGOOD encourages data collected online to provide new information... without altering rewards.'",
          "suggested_fix": "Either rename/expand the family to 'exploration and adaptive objectives' with a planning sub-mechanism, or move PTGOOD into a separate planning/exploration family. State explicitly in the text that PTGOOD's abstract describes planning-based exploration and does not report an uncertainty estimator."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "ODT is placed in the policy-architecture family, but the mechanism its abstract emphasizes is a training-objective/exploration device (sequence-level entropy regularizers with autoregressive modeling) rather than a policy-class or representation change. The classification is defensible only via the sequence-model policy class, which the review does not argue.",
          "source_evidence": "ODT abstract: 'Our framework uses sequence-level entropy regularizers in conjunction with autoregressive modeling objectives for sample-efficient exploration and finetuning.'",
          "suggested_fix": "Add one sentence explaining that ODT's basis for inclusion is its transformer/sequence-model policy class, or list ODT as a boundary case whose entropy-regularized objective also serves an exploration role."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "Several statements present cross-paper synthesis as if it were reported by the authors, and some labels are interpretive extensions of abstract wording. Examples: ODT's finetuning gains are said to indicate 'that offline pretraining provides a strong foundation for online improvement'; SUNG's use of conservative objectives is said to 'link' it to value calibration; BAQ's 'implicit behavioral model' is labeled 'representation learning'; Cal-QL's calibrated initialization is described as 'safe', a term the abstract does not use.",
          "source_evidence": "ODT abstract reports only that 'ODT is competitive with the state-of-the-art in absolute performance on the D4RL benchmark but shows much more significant gains during the finetuning procedure.' SUNG abstract reports 'applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples' without framing this as value calibration. BAQ abstract says 'implicit behavioral model derived from offline data' without using the term representation learning.",
          "suggested_fix": "Mark inferences explicitly (e.g., 'we read this as...', 'this suggests...') and keep author-reported claims in a separate clause, so reported findings and synthesis across papers are clearly distinguished throughout."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "The limitation entry for PA-RL states that 'limitations and detailed experimental conditions are not reported', which is overbroad: the abstract does report specific experimental conditions and results (7B OpenVLA policy, 40 minutes of real-world fine-tuning, 40% to 70% success, up to 2x sample-efficiency improvement). The review neither uses nor acknowledges these reported numbers, which weakens the comparison it says is impossible.",
          "source_evidence": "PA-RL abstract: 'PA-RL improves the performance and sample-efficiency by up to 2 times compared to existing offline RL and online fine-tuning methods. We show the first result that successfully fine-tunes OpenVLA, a 7B generalist robot policy, autonomously with Cal-QL, an online RL fine-tuning algorithm, improving from 40% to 70% in the real world in 40 minutes.'",
          "suggested_fix": "Narrow the claim to what is actually missing (e.g., full hyperparameter settings, per-task variance, and stated limitations), and report the conditions and numbers the abstract does give."
        },
        {
          "kind": "missing_information",
          "severity": "minor",
          "description": "FQL, SSCP, SPOT and MOTO are described as members of OtO method families, but their abstracts present them primarily as offline RL (or model-based) methods that are also evaluated in or applicable to offline-to-online settings. The review does not flag this difference in primary setting, which matters for comparing OtO-specific mechanisms against methods whose main contribution is offline training or a benchmark-independent algorithm.",
          "source_evidence": "FQL abstract: 'we experimentally show that FQL leads to strong performance across 73 challenging state- and pixel-based OGBench and D4RL tasks in offline RL and offline-to-online RL.' SSCP abstract: 'Our method scales effectively to offline, offline-to-online, and online RL settings.' SPOT abstract reports state-of-the-art 'on standard benchmarks for offline RL' with pluggable fine-tuning. MOTO abstract frames the work as 'offline pre-training and online fine-tuning'.",
          "suggested_fix": "Add a sentence in the classification criteria noting that some cited papers treat offline-to-online as one of several evaluated settings rather than as the central contribution, and state that the family assignment reflects the mechanism described in the abstract, not the paper's headline setting."
        },
        {
          "kind": "missing_information",
          "severity": "minor",
          "description": "The boundary-case section claims that [arXiv:2110.10905] 'combines goal-aware state information (representation learning) with a unified framework' and 'potentially span[s] multiple categories', but the abstract does not report what the unified framework's mechanism is, so the claim that it spans categories is speculative and the parenthetical label is an unsupported interpretation.",
          "source_evidence": "2110.10905 abstract: 'we propose a unified offline-to-online RL framework that resolves the transition performance drop issue. Additionally, we introduce goal-aware state information to the RL agent, which can greatly reduce task complexity and accelerate policy learning. Combined with an advanced unsupervised representation learning module...' No mechanism for the transition-drop fix is specified.",
          "suggested_fix": "Either state plainly that the abstract does not report the mechanism of the unified framework, so category placement cannot be determined from it, or remove this paper as a boundary case and note the gap in the limitations paragraph."
        },
        {
          "kind": "invalid_comparison",
          "severity": "minor",
          "description": "The conclusion asserts that OtO RL 'has evolved from simple offline pretraining followed by online fine-tuning to sophisticated methods' and that 'current methods are often tailored to specific policy classes or domains', but no cited abstract supports a temporal-evolution claim or the generality claim across the selected set; the review's own limitation section states that generalizability is 'not fully established'.",
          "source_evidence": "None of the supplied abstracts reports a survey, trend analysis, or comparison of method generations. The review's own unresolved_issues state: 'The generalizability of OtO methods across diverse policy classes, domains, and dataset qualities is not fully established due to the lack of standardized benchmarks and comprehensive evaluations.'",
          "suggested_fix": "Reframe as the reviewer's synthesis (e.g., 'the selected papers suggest...') and restrict the claim to the cited set, or drop the evolution claim and keep only the supported statement that the three families are complementary."
        },
        {
          "kind": "citation_error",
          "severity": "minor",
          "description": "Cal-QL's result is paraphrased as outperforming 'state-of-the-art methods on 9/11 fine-tuning benchmark tasks', which matches the abstract, but the review then says 'the exact nature of the 2/11 tasks where it did not outperform' — this arithmetic framing is the reviewer's inference from '9/11', not a reported count, and the same 2/11 wording recurs in the limitations list.",
          "source_evidence": "Cal-QL abstract: 'Cal-QL outperforms state-of-the-art methods on 9/11 fine-tuning benchmark tasks that we study in this paper.' The abstract does not state a '2/11' figure or identify the remaining tasks.",
          "suggested_fix": "Reword to 'on the remaining tasks of the 11 studied (not identified in the abstract) Cal-QL is not reported to outperform' to keep the reported 9/11 figure and mark the remainder as reviewer arithmetic."
        },
        {
          "kind": "irrelevant_content",
          "severity": "minor",
          "description": "The review is otherwise on-topic and within the 10-15 citation requirement (11 papers, all in the candidate set, none cited outside the supplied evidence), but it underuses several supplied abstracts that directly address the research questions (e.g., D5RL's explicit statement that offline RL methods 'can provide effective initializations for online finetuning', MADT's offline-pretraining-to-online-fine-tuning study, and the policy-constraint/ensemble work on stable online fine-tuning), so the coverage of 'how online interaction builds on offline training' rests on a narrow subset.",
          "source_evidence": "D5RL abstract: 'offline RL methods can provide effective initializations for online finetuning to overcome challenges with exploration... supports both offline RL and online fine-tuning evaluation'. MADT abstract: 'the paradigm of offline pre-training with online fine-tuning has not been studied... the pre-trained MADT significantly improves sample efficiency'. 2303.14716 abstract: 'we show how such an approach can facilitate stable online fine tuning, allowing for continued policy improvement while avoiding severe performance drops.'",
          "suggested_fix": "Optionally cite one or two of these to strengthen the research-question section, staying within the 15-citation cap (e.g., replace the weakest existing citation or add one and remove another), while keeping every added claim traceable to the quoted abstract."
        }
      ]
    },
    "error": null
  },
  {
    "step": 10,
    "agent": "verification.weak",
    "targets": [
      "2412.06685",
      "2110.10905",
      "2401.03306",
      "2502.02538",
      "2506.21427"
    ],
    "valid": false,
    "output": null,
    "error": "Agent exhausted its request limit without a valid artifact"
  },
  {
    "step": 12,
    "agent": "verification.weak",
    "targets": [
      "review"
    ],
    "valid": false,
    "output": null,
    "error": "Agent exhausted its request limit without a valid artifact"
  },
  {
    "step": 14,
    "agent": "verification.weak",
    "targets": [
      "review"
    ],
    "valid": false,
    "output": null,
    "error": "Agent exhausted its request limit without a valid artifact"
  },
  {
    "step": 15,
    "agent": "verification.strong",
    "targets": [
      "review"
    ],
    "valid": true,
    "output": {
      "target_id": "review",
      "target_version": 3,
      "target_type": "review",
      "passed": false,
      "issues": [
        {
          "kind": "requirement_violation",
          "severity": "major",
          "description": "The review body is 1,812 words, 162 words above the stated maximum of 1,650 and roughly 20% above the 1,500-word target; the supplied compliance check reports word_count_ok = false with words_above_max = 162. The content itself is on-topic and the section structure (classification criteria, method families, boundary cases, limitations) is present, so the failure is purely the length constraint.",
          "source_evidence": "checks: {\"words\": 1812, \"word_count_ok\": false, \"words_above_max\": 162, \"words_below_min\": 0}; requirements: target_words 1500, min_words 1350, max_words 1650.",
          "suggested_fix": "Cut at least 162 words (aim for ~1,500). The cheapest cuts are the long enumerated evidence-gap paragraph in 'Limitations and Evidence Gaps', which repeats facts already stated per method, and the restatement of the six families in the 'Concluding Synthesis'. Do not remove citations or any of the three required sections."
        },
        {
          "kind": "citation_error",
          "severity": "minor",
          "description": "Cal-QL is quoted with wording that does not appear in the abstract: the review writes that calibration is the property that \"enables effective online fine-tuning by taking the benefits of offline initializations\". The abstract says something different in form ('lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning'), so the passage is a reworded paraphrase presented inside quotation marks as a verbatim quote.",
          "source_evidence": "2303.05479 abstract: \"We show that offline RL algorithms that learn such calibrated value functions lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning.\"",
          "suggested_fix": "Either quote verbatim ('lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning') or drop the quotation marks and paraphrase, e.g. 'the authors present calibration as what lets offline initializations pay off during online fine-tuning'."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "Beeson and Montana [arXiv:2303.14716] is said to 'study the same mechanism' as SPOT's density-based support constraint. The abstract describes a behavioural-cloning term added to policy updates and frames policy constraints as a way of regulating ensemble uncertainty; it reports no density estimator, support-set model, or support constraint, so the identity with SPOT's mechanism is not supported and the paper arguably also borders the uncertainty family.",
          "source_evidence": "2303.14716 abstract: \"we examine the role of policy constraints as a mechanism for regulating uncertainty ... By incorporating behavioural cloning into policy updates, we show empirically that sufficient penalisation can be achieved with a much smaller ensemble size\". 2202.06239 abstract: \"SPOT adopts a VAE-based density estimator to explicitly model the support set of behavior policy\".",
          "suggested_fix": "Rephrase as a related but distinct constraint: 'Beeson and Montana study a behavioural-cloning constraint in the policy update that also regulates ensemble uncertainty', and note that the abstract does not report a density-based support model, so the placement is by mechanism analogy rather than identity."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "The SUNG boundary-case discussion says SUNG applies 'the same ingredient that anchors the support-constraint family'. That conflicts with the review's own definition of that family (constraints acting on the policy's support rather than on the value scale): SUNG's conservative offline objectives are value-side penalisation, which overlaps the value-conservatism territory rather than SPOT's density-based support regulariser. The abstract does not establish the identity claimed.",
          "source_evidence": "2306.07541 abstract: \"SUNG develops an adaptive exploitation method by applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples\"; 2202.06239 abstract: \"presents a simple but effective density-based regularization term\".",
          "suggested_fix": "Describe SUNG's overlap as conservative value objectives (overlapping the value-side family) plus a VAE density model reused as an uncertainty signal, instead of asserting it shares the support-constraint ingredient."
        },
        {
          "kind": "unsupported_claim",
          "severity": "minor",
          "description": "The opening states that all fifteen papers 'share a diagnosis' that offline value estimates are unreliable and that switching to online updates 'can produce a sharp drop before recovery'. Several abstracts support this (SUNG, BAQ, Li et al., Beeson and Montana), but the MADT abstract reports sample-efficiency gains without any transition drop, and D5RL is a benchmark proposal about saturating datasets, not a diagnosis of a fine-tuning drop.",
          "source_evidence": "2112.02845 abstract: \"When applied to online tasks, the pre-trained MADT significantly improves sample efficiency\" (no drop reported); 2408.08441 abstract describes benchmark construction (\"We propose a new benchmark for offline RL ...\") rather than a transition failure.",
          "suggested_fix": "Soften to a claim about the method papers ('most of the methods reviewed here are motivated by unreliable offline value estimates and the risk of a drop at the switch') and note that MADT and D5RL enter for other reasons (multi-agent transfer; benchmark design)."
        }
      ]
    },
    "error": null
  },
  {
    "step": 16,
    "agent": "verification.weak",
    "targets": [
      "2412.06685",
      "2110.10905",
      "2401.03306",
      "2502.02538",
      "2506.21427"
    ],
    "valid": true,
    "output": {
      "target_id": "group-efe9bb158a58",
      "target_version": 1,
      "target_type": "summary",
      "passed": true,
      "issues": []
    },
    "error": null
  },
  {
    "step": 17,
    "agent": "verification.weak",
    "targets": [
      "2303.14716",
      "2503.12222",
      "2202.06239",
      "2112.02845",
      "2408.08441"
    ],
    "valid": true,
    "output": {
      "target_id": "group-0f2518302aeb",
      "target_version": 1,
      "target_type": "summary",
      "passed": true,
      "issues": []
    },
    "error": null
  }
]
```


### Final Judge



```json
{
  "quality": 0.8065,
  "judgment": {
    "factual_accuracy": 0.78,
    "research_coverage": 0.85,
    "cross_paper_synthesis": 0.82,
    "citation_accuracy": 0.9,
    "instruction_compliance": 0.65,
    "major_errors": [
      "Length violation: the review is measured at 1812 words, exceeding the 1650-word maximum by 162 words and the 1500-word target by 312 words, although it otherwise follows the required section structure.",
      "The opening claim that all fifteen selected papers 'share a diagnosis' that offline value estimates are unreliable and that switching online causes a sharp drop is an overgeneralization. This diagnosis is not reported by D5RL [2408.08441], FQL [2502.02538], SSCP [2506.21427], or SPOT [2202.06239], among others.",
      "The Cal-QL quotation is not verbatim. The abstract [2303.05479] says calibrated value functions 'lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning,' not 'enables effective online fine-tuning by taking the benefits of offline initializations.'",
      "The boundary-case discussion conflates SUNG's conservative offline objectives with the support-constraint family. SUNG [2306.07541] applies conservative offline objectives to high-uncertainty samples, while SPOT [2202.06239] and Beeson and Montana [2303.14716] use density/support or behavioral-cloning constraints. The abstracts do not support calling these 'the same ingredient.'",
      "The statement that in SUNG, BAQ, and policy switching 'the uncertainty estimate is a control variable, not the optimized quantity' [2306.07541, 2511.03695, 2503.12222] is an inference from how the abstracts describe uncertainty use; the abstracts do not explicitly state that uncertainty is not optimized.",
      "The claim that BAQ's 'implicit behavioral model' is a 'representation-level component' [2511.03695] is explicitly flagged as inference in the review, but it remains unsupported by the abstract, which gives no architecture or representation detail."
    ],
    "evaluation_reason": "The review is structurally strong: it has the requested sections, cites 15 candidate papers by arXiv ID, and gives a clear mechanism-based taxonomy with multiple boundary cases. It substantially addresses both research questions, especially how online interaction builds on offline training and which mechanisms distinguish approaches. However, it exceeds the maximum word count, contains several unsupported generalizations, misquotes Cal-QL, and conflates conservative value objectives with support constraints in the SUNG boundary case. Most factual claims are traceable to abstracts, but not all, so factual accuracy and synthesis are good but not fully reliable. Citation accuracy is high because all cited IDs are in the candidate set and no outside evidence is introduced, despite the Cal-QL misquotation.",
    "evidence": [
      "The review cites exactly 15 papers, all present in the candidate set: 2502.02538, 2506.21427, 2408.08441, 2303.05479, 2202.06239, 2303.14716, 2306.07541, 2511.03695, 2503.12222, 2310.05723, 2202.05607, 2412.06685, 2401.03306, 2112.02845, and 2110.10905.",
      "It includes the required sections: 'Classification Criteria,' 'Method Families and Representative Studies,' and 'Boundary Cases,' plus a section on how online interaction builds on offline training.",
      "It distinguishes reported findings from synthesis in several places, e.g. 'Our reading is that these results jointly support the weaker claim...' and 'the representation reading is an inference.'",
      "It identifies missing abstract details, such as BAQ not naming benchmarks [2511.03695], PTGOOD not giving the number of continuous control tasks [2310.05723], FQL and SSCP reporting no numerical scores [2502.02538, 2506.21427], and MOTO reporting no quantitative comparisons [2401.03306].",
      "Measured compliance reports 1812 words, which is 162 words above the maximum of 1650 and 312 words above the 1500-word target.",
      "The opening generalization is contradicted by the D5RL abstract [2408.08441], which describes a benchmark for offline RL and online fine-tuning rather than a diagnosis of sharp offline-to-online drops, and by FQL [2502.02538] and SSCP [2506.21427], which present methods evaluated across settings rather than a shared failure diagnosis.",
      "Cal-QL [2303.05479] abstract: 'We show that offline RL algorithms that learn such calibrated value functions lead to effective online fine-tuning, enabling us to take the benefits of offline initializations in online fine-tuning.' The review's quoted wording is altered.",
      "SUNG [2306.07541] abstract: 'applying conservative offline RL objectives to high-uncertainty samples and standard online RL objectives to low-uncertainty samples.' SPOT [2202.06239] abstract: 'VAE-based density estimator to explicitly model the support set of behavior policy.' These are distinct mechanisms, so the review's 'same ingredient' boundary claim is unsupported.",
      "PA-RL [2412.06685] abstract reports fine-tuning OpenVLA 'autonomously with Cal-QL' and improving 'from 40% to 70% in the real world in 40 minutes.' The review correctly reports this, but its broader claim that this pairs PA-RL's improvement operator with Cal-QL is a plausible composition rather than an explicitly stated algorithmic detail in the abstract.",
      "The review's limitation section is generally accurate: SPOT [2202.06239], Beeson and Montana [2303.14716], policy switching [2503.12222], and MADT [2112.02845] report no numerical values in their abstracts; Li et al. [2110.10905] give neither quantitative results nor named tasks."
    ]
  },
  "usage": {
    "prompt_tokens": 17084,
    "completion_tokens": 6838,
    "reasoning_tokens": 5546,
    "answer_tokens": 1292,
    "total_tokens": 23922,
    "cached_tokens": 0,
    "api_calls": 1,
    "latency": 33.69850250054151
  }
}
```
