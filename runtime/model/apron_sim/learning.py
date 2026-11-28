"""A real, deliberately modest PPO scheduler for the executable S prototype.

This is a centralized cooperative assignment policy, not MADDPG/MAPPO and not a
decentralized MARL implementation. The actor scores task--vehicle candidate
pairs with shared weights. A centralized critic observes candidate summaries.
The environment owns route/reservation safety; no continuous safety projection
or learned shield is claimed here. Monte-Carlo team returns use gamma=1.
"""
from __future__ import annotations

import csv
import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical

FEATURE_DIM = 12
CRITIC_DIM = FEATURE_DIM * 3 + 4
ALGORITHM = "centralized cooperative categorical PPO; MC terminal returns gamma=1"


def team_reward(result: dict[str, Any]) -> float:
    """Frozen dimensionless team objective; censored flights are penalized.

    objective_delay_min includes a restricted lower-bound delay for every
    arrived flight; it is not a completed-flight-only estimator. Modelled
    conflicts/violations are safety proxies, never a real-world risk estimate.
    """
    d, k = result["diagnostics"], result["kpis"]
    arrived = max(int(d["arrived_flights"]), 1)
    return float(
        -float(d["objective_delay_min"]) / 30.0
        -4.0 * float(d["censored_flights"]) / arrived
        -0.002 * float(k["K5_conflicts_per_1000"])
        -0.02 * float(k["K6_violations_per_1000"])
        -0.05 * float(d["mean_task_wait_min"]) / 30.0
    )


def critic_observation(features: np.ndarray, context: dict[str, Any]) -> np.ndarray:
    """Fixed 40D global summary, intentionally distinct from original 48D obs."""
    x = np.asarray(features, dtype=np.float32)
    total = max(float(context.get("remaining_flights", 0)) + float(context.get("completed_flights", 0)), 1.0)
    extras = np.asarray([
        float(context.get("time", 0)) / 21600.0,
        float(context.get("remaining_flights", 0)) / total,
        float(context.get("completed_flights", 0)) / total,
        math.log1p(len(x)) / 8.0,
    ], dtype=np.float32)
    return np.concatenate((x.mean(0), x.max(0), x.min(0), extras))


class CandidateActorCritic(nn.Module):
    """Permutation-equivariant candidate scorer and centralized value model."""

    def __init__(self, hidden: int = 32):
        super().__init__()
        self.actor = nn.Sequential(nn.Linear(FEATURE_DIM, hidden), nn.Tanh(),
                                   nn.Linear(hidden, hidden), nn.Tanh(), nn.Linear(hidden, 1))
        self.critic = nn.Sequential(nn.Linear(CRITIC_DIM, hidden), nn.Tanh(),
                                    nn.Linear(hidden, hidden), nn.Tanh(), nn.Linear(hidden, 1))
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.orthogonal_(module.weight, gain=math.sqrt(2))
                nn.init.zeros_(module.bias)
        nn.init.orthogonal_(self.actor[-1].weight, gain=0.01)
        nn.init.orthogonal_(self.critic[-1].weight, gain=1.0)

    def logits(self, candidates: torch.Tensor) -> torch.Tensor:
        return self.actor(candidates).squeeze(-1)


@dataclass
class PPOConfig:
    episodes: int = 80
    episodes_per_update: int = 8
    epochs: int = 4
    minibatch_size: int = 128
    hidden: int = 32
    learning_rate: float = 0.0003
    clip_ratio: float = 0.2
    value_clip: float = 0.2
    entropy_coefficient: float = 0.01
    value_coefficient: float = 0.5
    max_grad_norm: float = 0.5
    validation_every: int = 16
    gamma: float = 1.0


@dataclass
class Decision:
    features: np.ndarray
    critic_state: np.ndarray
    action: int
    old_logprob: float
    old_value: float
    terminal_return: float = 0.0


class RolloutPolicy:
    def __init__(self, model: CandidateActorCritic, rng: np.random.Generator,
                 stochastic: bool = True, record: bool = True):
        self.model, self.rng = model, rng
        self.stochastic, self.record = stochastic, record
        self.decisions: list[Decision] = []

    def __call__(self, features: np.ndarray, context: dict[str, Any]) -> np.ndarray:
        x = np.asarray(features, dtype=np.float32)
        if x.ndim != 2 or x.shape[1] != FEATURE_DIM or len(x) < 1:
            raise ValueError(f"expected candidates x {FEATURE_DIM}, got {x.shape}")
        state = critic_observation(x, context)
        with torch.no_grad():
            logits = self.model.logits(torch.from_numpy(x))
            value = self.model.critic(torch.from_numpy(state)).item() if self.record else 0.0
        raw = logits.numpy().astype(np.float64)
        action = int(np.argmax(raw + self.rng.gumbel(size=len(raw)))) if self.stochastic else int(np.argmax(raw))
        if self.record:
            logprob = float(torch.log_softmax(logits, dim=0)[action])
            self.decisions.append(Decision(x.copy(), state, action, logprob, value))
        # Engine argmax implements this exact categorical proposal. The
        # environment may then defer its route/docking using the common shield.
        scores = np.zeros(len(x), dtype=np.float64)
        scores[action] = 1.0
        return scores


def _padded_batch(decisions: list[Decision], indices: np.ndarray):
    rows = [decisions[int(i)] for i in indices]
    max_n = max(len(r.features) for r in rows)
    x = np.zeros((len(rows), max_n, FEATURE_DIM), dtype=np.float32)
    mask = np.zeros((len(rows), max_n), dtype=bool)
    for i, row in enumerate(rows):
        n = len(row.features)
        x[i, :n] = row.features
        mask[i, :n] = True
    return (torch.from_numpy(x), torch.from_numpy(mask),
            torch.from_numpy(np.stack([r.critic_state for r in rows])),
            torch.tensor([r.action for r in rows], dtype=torch.long),
            torch.tensor([r.old_logprob for r in rows]),
            torch.tensor([r.old_value for r in rows]),
            torch.tensor([r.terminal_return for r in rows]))


def ppo_update(model: CandidateActorCritic, optimizer: torch.optim.Optimizer,
               decisions: list[Decision], config: PPOConfig,
               rng: np.random.Generator) -> dict[str, float]:
    if not decisions:
        raise ValueError("empty on-policy rollout")
    advantages = np.asarray([d.terminal_return - d.old_value for d in decisions], dtype=np.float32)
    advantages = (advantages - advantages.mean()) / max(float(advantages.std()), 1e-8)
    stats: list[tuple[float, ...]] = []
    for _ in range(config.epochs):
        permutation = rng.permutation(len(decisions))
        for start in range(0, len(permutation), config.minibatch_size):
            idx = permutation[start:start + config.minibatch_size]
            x, mask, states, action, old_logprob, old_value, returns = _padded_batch(decisions, idx)
            logits = model.logits(x).masked_fill(~mask, -1e9)
            dist = Categorical(logits=logits)
            new_logprob = dist.log_prob(action)
            ratio = (new_logprob - old_logprob).exp()
            adv = torch.from_numpy(advantages[idx])
            surrogate = torch.minimum(ratio * adv, ratio.clamp(1-config.clip_ratio, 1+config.clip_ratio) * adv)
            policy_loss = -surrogate.mean()
            value = model.critic(states).squeeze(-1)
            clipped_value = old_value + (value - old_value).clamp(-config.value_clip, config.value_clip)
            value_loss = 0.5 * torch.maximum((value-returns).square(), (clipped_value-returns).square()).mean()
            entropy = dist.entropy().mean()
            loss = policy_loss + config.value_coefficient * value_loss - config.entropy_coefficient * entropy
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            grad_norm = torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
            optimizer.step()
            with torch.no_grad():
                approx_kl = ((ratio - 1) - (new_logprob - old_logprob)).mean()
                clip_fraction = ((ratio - 1).abs() > config.clip_ratio).float().mean()
            stats.append((float(policy_loss.detach()), float(value_loss.detach()),
                          float(entropy.detach()), float(approx_kl), float(clip_fraction), float(grad_norm)))
    means = np.mean(stats, axis=0)
    return dict(zip(("policy_loss", "value_loss", "entropy", "approx_kl", "clip_fraction", "grad_norm"), map(float, means)))


def result_row(result: dict[str, Any]) -> dict[str, Any]:
    row = {"reward": team_reward(result), **result["kpis"]}
    for name in ("objective_delay_min", "arrived_flights", "completed_flights", "censored_flights",
                 "task_completion_rate", "mean_task_wait_min", "unsafe_overlap_pairs", "shield_interventions",
                 "decision_count", "committed_events", "total_distance_m"):
        if name in result["diagnostics"]:
            row[name] = result["diagnostics"][name]
    return row


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for row in rows for k in row))
    if not keys:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def evaluate_policy(model: CandidateActorCritic, env_config: dict[str, Any], seeds: list[int],
                    simulator: Callable, workers: int = 1) -> list[dict[str, Any]]:
    model.eval()
    rows = []
    for seed in seeds:
        policy = RolloutPolicy(model, np.random.default_rng(0), stochastic=False, record=False)
        started = time.perf_counter()
        result = simulator({**env_config, "seed": seed, "fidelity": "full", "shield": True},
                           policy=policy, workers=workers, trace=False)
        rows.append({"scenario_seed": seed, "wall_seconds": time.perf_counter()-started, **result_row(result)})
    return rows


def train_policy(env_config: dict[str, Any], learner_seed: int, validation_seeds: list[int],
                 output_dir: Path, simulator: Callable, config: PPOConfig | None = None,
                 workers: int = 1, train_env_seed_base: int = 100000,
                 progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Fixed-budget PPO; only full-engine VAL scenarios select checkpoints."""
    config = config or PPOConfig()
    if config.gamma != 1.0:
        raise ValueError("This MC team-return implementation requires gamma=1")
    if config.episodes % config.episodes_per_update:
        raise ValueError("episodes must be an exact number of complete on-policy batches")
    output_dir.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    torch.manual_seed(learner_seed)
    np_rng = np.random.default_rng(learner_seed)
    model = CandidateActorCritic(config.hidden)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate, eps=1e-5)
    metadata = {"algorithm": ALGORITHM, "learner_seed": learner_seed, "env_config": env_config,
                "ppo": asdict(config), "workers": workers, "validation_seeds": validation_seeds,
                "train_env_seed_base": train_env_seed_base, "train_seed_formula": "base + learner_seed*1000 + episode_index_1_based",
                "actor_observation_dim": FEATURE_DIM, "critic_observation_dim": CRITIC_DIM,
                "selection": "max mean full-engine validation team_reward; earlier checkpoint wins exact ties"}
    (output_dir/"hyperparameters.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    curves, validations, updates = [], [], []
    best_reward, best_episode, joint_decisions = -float("inf"), 0, 0
    start = time.perf_counter()
    training_wall = 0.0

    def validate(episode: int):
        nonlocal best_reward, best_episode
        rows = evaluate_policy(model, env_config, validation_seeds, simulator, workers)
        score = float(np.mean([r["reward"] for r in rows]))
        validations.extend({"episode": episode, **r} for r in rows)
        if score > best_reward:
            best_reward, best_episode = score, episode
            torch.save({"model_state": model.state_dict(), "metadata": metadata,
                        "selected_episode": episode, "validation_reward": score}, output_dir/"best_model.pt")
        torch.save({"model_state": model.state_dict(), "metadata": metadata,
                    "episode": episode, "validation_reward": score}, output_dir/f"checkpoint_{episode:04d}.pt")
        write_csv(output_dir/"validation.csv", validations)
        if progress:
            progress(f"seed={learner_seed} fidelity={env_config['fidelity']} ep={episode} val={score:.4f} best_ep={best_episode}")

    validate(0)
    for batch_start in range(0, config.episodes, config.episodes_per_update):
        model.train()
        decisions: list[Decision] = []
        batch_start_wall = time.perf_counter()
        for offset in range(config.episodes_per_update):
            episode = batch_start + offset + 1
            env_seed = train_env_seed_base + learner_seed*1000 + episode
            policy = RolloutPolicy(model, np_rng, stochastic=True, record=True)
            episode_start = time.perf_counter()
            result = simulator({**env_config, "seed": env_seed}, policy=policy, workers=workers, trace=False)
            episode_wall = time.perf_counter() - episode_start
            reward = team_reward(result)
            for d in policy.decisions:
                d.terminal_return = reward
            decisions.extend(policy.decisions)
            joint_decisions += len(policy.decisions)
            curves.append({"episode": episode, "env_seed": env_seed, "joint_decisions_episode": len(policy.decisions),
                           "joint_decisions_cumulative": joint_decisions, "simulation_wall_seconds": episode_wall,
                           **result_row(result)})
        stats = ppo_update(model, optimizer, decisions, config, np_rng)
        training_wall += time.perf_counter() - batch_start_wall
        end_episode = batch_start + config.episodes_per_update
        updates.append({"end_episode": end_episode, "batch_joint_decisions": len(decisions),
                        "joint_decisions_cumulative": joint_decisions, "training_wall_seconds": training_wall, **stats})
        write_csv(output_dir/"training_curve.csv", curves)
        write_csv(output_dir/"updates.csv", updates)
        if end_episode % config.validation_every == 0 or end_episode == config.episodes:
            validate(end_episode)
    summary = {**metadata, "status": "COMPLETED", "selected_episode": best_episode,
               "selected_validation_reward": best_reward, "completed_episodes": config.episodes,
               "joint_decisions": joint_decisions, "training_wall_seconds": training_wall,
               "end_to_end_wall_seconds": time.perf_counter()-start,
               "checkpoint": str((output_dir/"best_model.pt").name)}
    (output_dir/"summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def load_policy(path: Path) -> tuple[CandidateActorCritic, dict[str, Any]]:
    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    model = CandidateActorCritic(checkpoint["metadata"]["ppo"]["hidden"])
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    return model, checkpoint
