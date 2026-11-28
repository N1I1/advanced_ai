# 正式 Train 全集训练

本轮实验按种子 42 打乱全部 280 个正式 Train 任务，逐一执行一个真实 Episode。覆盖 20 个一级主题，任务的候选集合共含 4,848 个不同 paper_id。每个任务最多 25 个调度步，因此整个遍历的理论上限为 7,000 步。完成情况以已持久化的 Episode 终止事件和 checkpoint 为准。综述通过验收的任务数另外统计。Validation 和 Test 不参与梯度更新与经验回放。

训练从独立初始化的 80→128→128→8 网络开始。默认在本机使用 Apple MPS，batch 为 64，收集满 500 个环境步后才开始梯度更新，目标网络每 500 个环境步同步。每一次 Agent 执行与 Judge 都通过同济 API。积分余额及 Token 到积分的换算未知。

## 查看进度

在仓库根目录运行：

```sh
uv run python -m scripts.full_training_status runs/full-train-epoch-01
```

该命令核对固定任务顺序、网络 checkpoint、已完成 Episode、训练事件、优化器更新数量和服务端报告的 Token。未知用量的请求单独计数。每 45 秒更新的健康状态保存在 runs/full-train-epoch-01/health.json。监测内容包括训练文件锁、非法动作、非有限参数、连续失败、持续无梯度更新和损失变化。预热阶段没有更新属于配置预期。原始调用、奖励、Q 值、产物和问题均按 Episode 存在 trajectories/episode-* 下。

## 中断与接续

最新训练状态位于 runs/full-train-epoch-01/checkpoint.pt，包含两个网络、优化器、回放与随机状态。对应 Episode 的 active.pkl 保存黑板、待执行动作及可能待完成的 Judge。恢复时会重用已成功返回并落盘的同一步请求。监控器还会保留间隔约 100 步的模型恢复点。历史模型快照用于诊断，完整续训使用同一运行目录中的最新模型与黑板。

同济明确返回积分不足后，训练器保存 quota_summary.json 和服务错误，并通过 runs/tongji-quota.json 停止后续请求。确认额度恢复后，将这个停止标志改名归档，保留原始记录。使用原运行目录和以下命令恢复：

```sh
uv run --locked python -m src.review_system.runner --scheduler dqn --split train --full-split --run full-train-epoch-01
```

运行锁防止两个进程同时修改 checkpoint。用户接手后可用独立的只读监测命令继续观察：

```sh
uv run python -m scripts.watch_full_training runs/full-train-epoch-01
```
