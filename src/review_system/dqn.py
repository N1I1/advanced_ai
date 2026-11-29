"""Standard masked DQN with FIFO replay. Training data comes only from the real environment."""

import random
import time
from collections import deque
from pathlib import Path

import torch
from torch import nn

from src.data_processing.common import digest

from .state import names


def resolve_device(choice):
    if choice == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    return torch.device(choice)


def masked_target(q, mask, done):
    if ((~done) & (~mask.any(dim=1))).any():
        raise ValueError("Empty nonterminal action mask")
    return q.masked_fill(~mask, -torch.inf).amax(dim=1).masked_fill(done, 0.0)


def network(state_dim, hidden, action_dim):
    widths = [state_dim, *hidden, action_dim]
    layers = []
    for i, (a, b) in enumerate(zip(widths, widths[1:])):
        layers.append(nn.Linear(a, b))
        if i < len(widths) - 2:
            layers.append(nn.ReLU())
    return nn.Sequential(*layers)


class Policy:
    def __init__(self, cfg, identity):
        self.cfg = cfg["dqn"]
        self.device = resolve_device(self.cfg["device"])
        self.names = names(cfg)
        self.actions = cfg["actions"]
        self.schema = digest(
            [
                cfg["state_version"],
                self.names,
                self.actions,
                cfg["version"],
                identity["prompts"],
                cfg["models"],
                cfg["reward"],
                identity["dataset_version"],
                cfg["weights"],
                self.cfg["hidden"],
            ]
        )
        if "state_normalization" in cfg:
            self.schema = digest([self.schema, cfg["state_normalization"], cfg["api"].get("output_caps")])
        self.signature = digest([self.schema, cfg])
        self.seed = cfg["seed"]
        self.rng = random.Random(self.seed)
        torch.manual_seed(cfg["seed"])
        self.online = network(len(self.names), self.cfg["hidden"], len(self.actions)).to(self.device)
        self.target = network(len(self.names), self.cfg["hidden"], len(self.actions)).to(self.device)
        self.target.load_state_dict(self.online.state_dict())
        self.target.eval()
        self.optimizer = torch.optim.Adam(self.online.parameters(), lr=self.cfg["learning_rate"])
        self.replay = deque(maxlen=self.cfg["capacity"])
        self.steps = 0

    def epsilon(self):
        c = self.cfg
        return c["epsilon_start"] + (c["epsilon_end"] - c["epsilon_start"]) * min(1, self.steps / c["decay"])

    def choose(self, state, mask, training):
        legal = [i for i, x in enumerate(mask) if x]
        if not legal:
            raise ValueError("No legal action")
        with torch.no_grad():
            q = self.online(torch.tensor(state, device=self.device, dtype=torch.float32)).tolist()
        eps = self.epsilon() if training else 0.0
        # Derive exploration from committed step count; a resumed pending action consumes no RNG twice.
        rng = random.Random(f"{self.seed}:{self.steps}")
        explore = training and rng.random() < eps
        action = rng.choice(legal) if explore else max(legal, key=q.__getitem__)
        return action, dict(epsilon=eps, q_values=q, selection="exploration" if explore else "exploitation")

    def td_values(self, state, action, reward, next_state, next_mask, done):
        """Compute chosen-action Q and the detached legal target shared by both trainers."""
        predicted = self.online(state).gather(1, action[:, None]).squeeze(1)
        with torch.no_grad():
            target = reward + self.cfg["gamma"] * masked_target(self.target(next_state), next_mask, done)
        return predicted, target

    def optimize(self, *batch):
        predicted, target = self.td_values(*batch)
        loss = nn.functional.smooth_l1_loss(predicted, target)
        self.optimizer.zero_grad()
        loss.backward()
        norm = nn.utils.clip_grad_norm_(self.online.parameters(), self.cfg["clip"], error_if_nonfinite=True)
        self.optimizer.step()
        return loss.detach(), predicted.detach(), target, norm

    def observe(self, e, step):
        if e["state_feature_names"] != self.names or not e["action_mask"][e["action"]]:
            raise ValueError("Transition identity mismatch")
        self.steps = step
        start = time.perf_counter()
        loss = None
        if e["reward"] is not None:
            self.replay.append(
                {
                    k: e[k]
                    for k in (
                        "episode_id",
                        "step_id",
                        "state",
                        "action_mask",
                        "action",
                        "reward",
                        "next_state",
                        "next_action_mask",
                        "done",
                        "termination_reason",
                    )
                }
            )
        if e["reward"] is not None and step >= self.cfg["warmup"] and len(self.replay) >= self.cfg["batch"]:
            rows = self.rng.sample(list(self.replay), self.cfg["batch"])

            def col(key, dtype):
                return torch.tensor([r[key] for r in rows], device=self.device, dtype=dtype)

            error, _, _, _ = self.optimize(
                col("state", torch.float32),
                col("action", torch.long),
                col("reward", torch.float32),
                col("next_state", torch.float32),
                col("next_action_mask", torch.bool),
                col("done", torch.bool),
            )
            loss = error.item()
        sync = step % self.cfg["sync"] == 0
        if sync:
            self.target.load_state_dict(self.online.state_dict())
        if self.device.type == "mps":
            torch.mps.synchronize()
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)
        return dict(
            loss=loss,
            target_sync=sync,
            replay_size=len(self.replay),
            device=str(self.device),
            train_seconds=time.perf_counter() - start,
        )

    def save(self, path: Path, progress: dict):
        temp = path.with_suffix(".tmp")
        torch.save(
            dict(
                online=self.online.state_dict(),
                target=self.target.state_dict(),
                optimizer=self.optimizer.state_dict(),
                replay=list(self.replay),
                epsilon=self.epsilon(),
                steps=self.steps,
                rng=self.rng.getstate(),
                torch_rng=torch.get_rng_state(),
                schema=self.schema,
                actions=self.actions,
                features=self.names,
                signature=self.signature,
                progress=progress,
            ),
            temp,
        )
        temp.replace(path)

    def load(self, path: Path, weights_only=False):
        ck = torch.load(path, weights_only=True, map_location="cpu")
        if ck["schema"] != self.schema or (not weights_only and ck["signature"] != self.signature):
            raise ValueError("Incompatible checkpoint")
        self.online.load_state_dict(ck["online"])
        self.target.load_state_dict(ck["target"])
        if not weights_only:
            self.optimizer.load_state_dict(ck["optimizer"])
            self.replay.extend(ck["replay"])
            self.steps = ck["steps"]
            self.rng.setstate(ck["rng"])
            torch.set_rng_state(ck["torch_rng"])
        return ck["progress"]
