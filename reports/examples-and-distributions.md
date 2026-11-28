# 三条真实任务与正式版数据分布

以下每条保留原指令和 30 篇候选论文的原始顺序，展示名采用元数据中的英文标题。三个例子分别取自训练、验证、测试集。难度和相关性属于独立评估信息。

## 训练集 · 检索增强生成 · 文档重排序

任务类型为 Taxonomy，检索难度为 Easy。评估标注中有 25 篇正例、2 篇困难负例和 3 篇普通负例。任务键为 `81d4a3c8e40176e61f0a`。

> Write a literature review in English on Document reranking within Retrieval-augmented generation. Cover papers first submitted from 2020 through 2025. Classify the approaches by how they work. Explain the basis for each category and discuss at least one case that could span categories. Address the following questions. How do rerankers decide which retrieved passages to present first? Which mechanisms distinguish the approaches, and where might one study fit more than one category? Use sections on classification criteria, method families and representative studies, and boundary cases. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.

| 候选论文原题 | 首次提交年份 |
|---|---:|
| Optimizing Retrieval-Augmented Generation of Medical Content for Spaced Repetition Learning | 2025 |
| EduMod-LLM: A Modular Approach for Designing Flexible and Transparent Educational Assistants | 2025 |
| Knowledge Compression via Question Generation: Enhancing Multihop Document Retrieval without Fine-tuning | 2025 |
| ModernBERT + ColBERT: Enhancing biomedical RAG through an advanced re-ranking retriever | 2025 |
| Two Causes, Not One: Rethinking Omission and Fabrication Hallucinations in MLLMs | 2025 |
| LLM Optimization Unlocks Real-Time Pairwise Reranking | 2025 |
| 1-800-SHARED-TASKS at RegNLP: Lexical Reranking of Semantic Retrieval (LeSeR) for Regulatory Question Answering | 2024 |
| ReliabilityRAG: Effective and Provably Robust Defense for RAG-based Web-Search | 2025 |
| Language Model Re-rankers are Fooled by Lexical Similarities | 2025 |
| Surface-Based Retrieval Reduces Perplexity of Retrieval-Augmented Language Models | 2023 |
| BERGEN: A Benchmarking Library for Retrieval-Augmented Generation | 2024 |
| Neural Catalog: Scaling Species Recognition with Catalog of Life-Augmented Generation | 2025 |
| Benchmarking Retrieval-Augmented Generation for Chemistry | 2025 |
| Roles of MLLMs in Visually Rich Document Retrieval for RAG: A Survey | 2025 |
| LLMs Know What They Need: Leveraging a Missing Information Guided Framework to Empower Retrieval-Augmented Generation | 2024 |
| Chain-of-Thought Poisoning Attacks against R1-based Retrieval-Augmented Generation Systems | 2025 |
| Graph-Based Re-ranking in Information Retrieval and Beyond: A Survey | 2025 |
| Literature-Grounded Novelty Assessment of Scientific Ideas | 2025 |
| Multimodal Retrieval-Augmented Generation with Large Language Models for Medical VQA | 2025 |
| ICLERB: In-Context Learning Embedding and Reranker Benchmark | 2024 |
| TokMem: One-Token Procedural Memory for Large Language Models | 2025 |
| SciRerankBench: Benchmarking Rerankers Towards Scientific Retrieval-Augmented Generation with LLMs | 2025 |
| RAG-BioQA: A Retrieval-Augmented Generation Framework for Long-Form Biomedical Question Answering | 2025 |
| Optimizing RAG Pipelines for Arabic: A Systematic Analysis of Core Components | 2025 |
| RAGGED: Towards Informed Design of Scalable and Stable RAG Systems | 2024 |
| GRADA: Graph-based Reranking against Adversarial Documents Attack | 2025 |
| Concurrent Brainstorming & Hypothesis Satisfying: An Iterative Framework for Enhanced Retrieval-Augmented Generation (R2CBR3H-SR) | 2024 |
| LimRank: Less is More for Reasoning-Intensive Information Reranking | 2025 |
| Teaching with Lies: Curriculum DPO on Synthetic Negatives for Hallucination Detection | 2025 |
| Lighting the Way for BRIGHT: Reproducible Baselines with Anserini, Pyserini, and RankLLM | 2025 |

## 验证集 · 多智能体强化学习 · 协作学习

任务类型为 Comparison，检索难度为 Hard。评估标注中有 15 篇正例、12 篇困难负例和 3 篇普通负例。任务键为 `c0a71bafac06047f9e18`。

> Write a literature review in English on Cooperative learning within Multi-agent reinforcement learning. Cover papers first submitted from 2015 through 2025. Compare the task settings, assumptions, and evaluation evidence across studies. Identify conditions that limit direct comparisons. Address the following questions. How do agents learn cooperative policies from a joint objective? Which approaches were studied under comparable conditions, and which differences could reflect the task or evaluation setting? Set out the dimensions of comparison, present an evidence comparison table, and discuss limits on comparability. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.

| 候选论文原题 | 首次提交年份 |
|---|---:|
| Optimizing Large-Scale Fleet Management on a Road Network using Multi-Agent Deep Reinforcement Learning with Graph Neural Network | 2020 |
| A Multi-Agent Reinforcement Learning Approach For Safe and Efficient Behavior Planning Of Connected Autonomous Vehicles | 2020 |
| Diffusion Models for Offline Multi-agent Reinforcement Learning with Safety Constraints | 2024 |
| VDFD: Multi-Agent Value Decomposition Framework with Disentangled World Model | 2023 |
| LLM Collaboration With Multi-Agent Reinforcement Learning | 2025 |
| Learning Humanoid Arm Motion via Centroidal Momentum Regularized Multi-Agent Reinforcement Learning | 2025 |
| Towards Few-shot Coordination: Revisiting Ad-hoc Teamplay Challenge In the Game of Hanabi | 2023 |
| PowerNet: Multi-agent Deep Reinforcement Learning for Scalable Powergrid Control | 2020 |
| Cheap Talk Discovery and Utilization in Multi-Agent Reinforcement Learning | 2023 |
| QTypeMix: Enhancing Multi-Agent Cooperative Strategies through Heterogeneous and Homogeneous Value Decomposition | 2024 |
| Logical Team Q-learning: An approach towards factored policies in cooperative MARL | 2020 |
| Clipped-Objective Policy Gradients for Pessimistic Policy Optimization | 2023 |
| Embedded Safety-Aligned Intelligence via Differentiable Internal Alignment Embeddings | 2025 |
| Revisiting Some Common Practices in Cooperative Multi-Agent Reinforcement Learning | 2022 |
| CORD: Generalizable Cooperation via Role Diversity | 2025 |
| Regularized Softmax Deep Multi-Agent $Q$-Learning | 2021 |
| Divergence-Regularized Multi-Agent Actor-Critic | 2021 |
| Search-o1: Agentic Search-Enhanced Large Reasoning Models | 2025 |
| Scalable Multi-Agent Model-Based Reinforcement Learning | 2022 |
| Deep Reinforcement Learning with Quantum-inspired Experience Replay | 2021 |
| Learning Decentralized Partially Observable Mean Field Control for Artificial Collective Behavior | 2023 |
| From Solo to Symphony: Orchestrating Multi-Agent Collaboration with Single-Agent Demos | 2025 |
| CTC: The Composite Task Challenge for Cooperative Multi-Agent Reinforcement Learning | 2025 |
| Counterfactual Conservative Q Learning for Offline Multi-agent Reinforcement Learning | 2023 |
| NQMIX: Non-monotonic Value Function Factorization for Deep Multi-Agent Reinforcement Learning | 2021 |
| Belief States for Cooperative Multi-Agent Reinforcement Learning under Partial Observability | 2025 |
| Finite-Sample Analysis of Decentralized Q-Learning for Stochastic Games | 2021 |
| Bridging Training and Execution via Dynamic Directed Graph-Based Communication in Cooperative Multi-Agent Systems | 2024 |
| Language-Driven Coordination and Learning in Multi-Agent Simulation Environments | 2025 |
| Major-Minor Mean Field Multi-Agent Reinforcement Learning | 2023 |

## 测试集 · 知识蒸馏 · Logit 蒸馏

任务类型为 Comprehensive，检索难度为 Medium。评估标注中有 20 篇正例、6 篇困难负例和 4 篇普通负例。任务键为 `0f2fe78836886aae16c3`。

> Write a literature review in English on Logit distillation within Knowledge distillation. Cover papers first submitted from 2015 through 2025. Connect each claim to its evidence by analyzing how the methods work, how they were evaluated, and where their conclusions apply. Address the following questions. How do output distributions provide supervision for a student model? What conclusions can be drawn by combining the available methods and evaluation evidence, and under what conditions do those conclusions hold? Organize the review into an overview of method families, an evidence matrix, and a discussion of limitations and open questions. Aim for approximately 1,500 words in the main text. Select and cite 10 to 15 relevant papers from the candidate set, citing each by its arXiv ID. Support factual claims with the abstracts and distinguish the authors' reported findings from your synthesis across papers. Identify limitations and state when the abstracts do not report a technical detail, experimental result, or condition needed for comparison.

| 候选论文原题 | 首次提交年份 |
|---|---:|
| CoDERT: Distilling Encoder Representations with Co-learning for Transducer-based Speech Recognition | 2021 |
| Designing Parameter and Compute Efficient Diffusion Transformers using Distillation | 2025 |
| Decoupled Knowledge Distillation | 2022 |
| Sampling-Aware Quantization for Diffusion Models | 2025 |
| Improvise, Adapt, Overcome -- Telescopic Adapters for Efficient Fine-tuning of Vision Language Models in Medical Imaging | 2025 |
| Distilling Future Temporal Knowledge with Masked Feature Reconstruction for 3D Object Detection | 2025 |
| Enhancing Logits Distillation with Plug\&Play Kendall's $\tau$ Ranking Loss | 2024 |
| Sinkhorn Distance Minimization for Knowledge Distillation | 2024 |
| Efficient training of lightweight neural networks using Online Self-Acquired Knowledge Distillation | 2021 |
| Scaling Large Vision-Language Models for Enhanced Multimodal Comprehension In Biomedical Image Analysis | 2025 |
| Improving Predictive Confidence in Medical Imaging via Online Label Smoothing | 2025 |
| RAPQ: Rescuing Accuracy for Power-of-Two Low-bit Post-training Quantization | 2022 |
| Temporal Separation with Entropy Regularization for Knowledge Distillation in Spiking Neural Networks | 2025 |
| Knowledge Distillation for Object Detection via Rank Mimicking and Prediction-guided Feature Imitation | 2021 |
| Multi-Level Decoupled Relational Distillation for Heterogeneous Architectures | 2025 |
| Towards a Unified View on Visual Parameter-Efficient Transfer Learning | 2022 |
| A Fast Knowledge Distillation Framework for Visual Recognition | 2021 |
| Semi-supervised Pathological Image Segmentation via Cross Distillation of Multiple Attentions | 2023 |
| Robust Active Distillation | 2022 |
| Teacher Agent: A Knowledge Distillation-Free Framework for Rehearsal-based Video Incremental Learning | 2023 |
| Knowledge Distillation via Query Selection for Detection Transformer | 2024 |
| Rich Action-semantic Consistent Knowledge for Early Action Prediction | 2022 |
| Layerwise Bregman Representation Learning with Applications to Knowledge Distillation | 2022 |
| Self-Distillation from the Last Mini-Batch for Consistency Regularization | 2022 |
| Generalized Kullback-Leibler Divergence Loss | 2025 |
| KDMOS:Knowledge Distillation for Motion Segmentation | 2025 |
| Class-aware Information for Logit-based Knowledge Distillation | 2022 |
| Cumulative Spatial Knowledge Distillation for Vision Transformers | 2023 |
| Adaptive Temperature Based on Logits Correlation in Knowledge Distillation | 2025 |
| MISSU: 3D Medical Image Segmentation via Self-distilling TransUNet | 2022 |

## 年份分布

按 arXiv v1 首次提交日期计算，实验池覆盖 2015-01-28 至 2025-12-31。实验池有 9,600 篇，任务实际使用 7,000 篇。最后一列把同一篇论文在不同任务中出现的次数分别计入，合计 12,000 个候选位置。

| 年份 | 实验池论文 | 占实验池 | 任务使用的不同论文 | 候选位置数 |
|---|---:|---:|---:|---:|
| 2015 | 13 | 0.14% | 9 | 20 |
| 2016 | 38 | 0.40% | 30 | 48 |
| 2017 | 81 | 0.84% | 70 | 135 |
| 2018 | 174 | 1.81% | 112 | 178 |
| 2019 | 319 | 3.32% | 243 | 435 |
| 2020 | 560 | 5.83% | 396 | 666 |
| 2021 | 784 | 8.17% | 529 | 905 |
| 2022 | 1,188 | 12.38% | 852 | 1,325 |
| 2023 | 1,183 | 12.32% | 967 | 1,908 |
| 2024 | 2,516 | 26.21% | 1,765 | 2,839 |
| 2025 | 2,744 | 28.58% | 2,027 | 3,541 |
| 合计 | 9,600 | 100% | 7,000 | 12,000 |

## 一级主题与子主题分布

按实验池中自动推断的 topic_labels 计数。每篇论文在同一一级主题内只计一次，可以同时出现在多个一级主题和子主题。任务各有一个指定的研究主题，按任务数计数时各主题互斥。

| 一级主题 | 实验池论文 | 占实验池 | 任务使用的不同论文 | 任务数 | 子主题及实验池论文数 |
|---|---:|---:|---:|---:|---|
| 大模型推理 | 689 | 7.18% | 484 | 20 | 思维链推理 314、搜索式推理 213、数学推理 221、推理优化 165 |
| 多智能体协作 | 676 | 7.04% | 481 | 20 | 任务分配 140、通信机制 287、角色分工 192、冲突消解 224 |
| 视觉语言模型 | 674 | 7.02% | 490 | 20 | 跨模态对齐 155、视觉问答 229、多模态推理 178、视觉语言幻觉 236 |
| 深度强化学习 | 637 | 6.64% | 419 | 20 | 价值函数方法 347、策略梯度 290、探索机制 200、经验回放 199 |
| 模型压缩与量化 | 600 | 6.25% | 470 | 20 | 模型剪枝 156、训练后量化 223、量化感知训练 171、低比特量化 228 |
| 持续学习 | 597 | 6.22% | 395 | 20 | 灾难性遗忘 423、经验回放 216、正则化方法 188、增量学习 278 |
| 联邦学习 | 590 | 6.15% | 394 | 20 | 非独立同分布 219、隐私保护 213、通信效率 211、个性化学习 171 |
| 扩散模型 | 584 | 6.08% | 414 | 20 | 扩散采样优化 157、条件生成 193、潜空间扩散 190、可控生成 165 |
| 大模型幻觉 | 580 | 6.04% | 442 | 20 | 幻觉检测 206、幻觉缓解 193、事实一致性 209、知识溯源 72 |
| 参数高效微调 | 567 | 5.91% | 432 | 20 | LoRA 230、Adapter 184、Prefix Tuning 103、Prompt Tuning 196 |
| 大模型对齐 | 542 | 5.65% | 390 | 20 | 人类反馈强化学习 359、偏好优化 273、安全对齐 73、奖励建模 303 |
| 知识蒸馏 | 542 | 5.65% | 379 | 20 | Logit 蒸馏 178、特征蒸馏 89、自蒸馏 177、大模型蒸馏 176 |
| 可解释人工智能 | 538 | 5.60% | 379 | 20 | 特征归因 184、反事实解释 143、可解释模型 162、解释可靠性 117 |
| Agent 任务规划 | 488 | 5.08% | 413 | 20 | 任务分解 167、规划搜索 197、动态重规划 42、自我反思 105 |
| 检索增强生成 | 461 | 4.80% | 378 | 20 | 检索策略 222、文档重排序 158、知识融合 194、迭代检索 120 |
| 多智能体强化学习 | 442 | 4.60% | 363 | 20 | 协作学习 229、信用分配 131、通信学习 62、集中式训练 159 |
| Agent 工具调用 | 382 | 3.98% | 292 | 20 | 工具选择 84、API 调用 142、工具学习 66、调用可靠性 191 |
| 长上下文建模 | 376 | 3.92% | 296 | 20 | 长上下文注意力 162、上下文压缩 42、位置编码扩展 74、长文本理解 141 |
| 离线强化学习 | 318 | 3.31% | 261 | 20 | 保守价值估计 136、分布外动作 97、行为约束 124、离线到在线学习 60 |
| Agent 记忆机制 | 299 | 3.11% | 240 | 20 | 短期记忆 66、长期记忆 161、经验检索 76、记忆更新 87 |
