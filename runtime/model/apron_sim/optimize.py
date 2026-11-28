"""Equal-evaluation-budget evolution of linear dispatch priority vectors.

This is an A9 policy-search proxy, not NSGA-II or a fixed aircraft/GSE schedule
optimizer. Full-model evaluation executes the selected vector online using the
same dispatcher and shield. It is deliberately labelled dynamic policy replay.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .learning import FEATURE_DIM, result_row, team_reward, write_csv

BASELINE_WEIGHTS = {
    "FIFO": [0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "EDD": [0, 4, 0.5, 0.25, 0, 0.5, 0, 0.5, 1, 0, 0, 0],
    "nearest_ready": [0, 0, 0.1, 1, 0, 0, 0, 0, 0, 0, 0, 0],
}


def priority_policy(weights: np.ndarray | list[float]) -> Callable:
    w = np.asarray(weights, dtype=np.float64)
    if w.shape != (FEATURE_DIM,):
        raise ValueError(f"expected {FEATURE_DIM} weights")
    return lambda features, context: np.asarray(features) @ w


@dataclass
class SearchConfig:
    generations: int = 8
    population: int = 8
    elites: int = 3
    initial_sigma: float = 1.5
    sigma_floor: float = 0.1
    weight_bound: float = 6.0


def search_priority(env_config: dict[str, Any], optimizer_seed: int, fitness_seeds: list[int],
                    output_dir: Path, simulator: Callable, config: SearchConfig | None = None,
                    progress: Callable[[str], None] | None = None) -> dict[str, Any]:
    config = config or SearchConfig()
    rng = np.random.default_rng(optimizer_seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    mean = np.asarray(BASELINE_WEIGHTS["EDD"], dtype=float)
    std = np.full(FEATURE_DIM, config.initial_sigma)
    # A common initial population in both fidelity arms includes three fixed
    # baselines and otherwise uses the paired optimizer random stream.
    archive, best_score, best_weights = [], -float("inf"), mean.copy()
    start = time.perf_counter()
    for generation in range(config.generations):
        population = rng.normal(mean, std, size=(config.population, FEATURE_DIM))
        population[:, 0] = 0  # Constant feature cannot affect candidate rankings.
        if generation == 0:
            for j, w in enumerate(BASELINE_WEIGHTS.values()):
                if j < config.population:
                    population[j] = w
        else:
            population[0] = best_weights  # Re-evaluated: consumes declared budget.
        population = np.clip(population, -config.weight_bound, config.weight_bound)
        scored = []
        for candidate_index, weights in enumerate(population):
            rewards = []
            for seed in fitness_seeds:
                candidate_start = time.perf_counter()
                result = simulator({**env_config, "seed": seed}, policy=priority_policy(weights), trace=False)
                rewards.append(team_reward(result))
                archive.append({"generation": generation, "candidate_index": candidate_index,
                                "candidate_id": generation*config.population + candidate_index,
                                "scenario_seed": seed, "wall_seconds": time.perf_counter()-candidate_start,
                                **{f"w{i}": float(w) for i, w in enumerate(weights)}, **result_row(result)})
            score = float(np.mean(rewards))
            scored.append((score, candidate_index))
            if score > best_score:
                best_score, best_weights = score, weights.copy()
        # Fitness and stable index determine elite selection. No EVAL access.
        elite_indices = [j for _, j in sorted(scored, key=lambda z: (-z[0], z[1]))[:config.elites]]
        elites = population[elite_indices]
        mean = elites.mean(axis=0)
        std = np.maximum(elites.std(axis=0), config.sigma_floor)
        write_csv(output_dir/"fitness_history.csv", archive)
        if progress:
            progress(f"optimizer={optimizer_seed} fidelity={env_config['fidelity']} generation={generation+1} best_fitness={best_score:.4f}")
    summary = {"algorithm": "diagonal-Gaussian elite evolution, scalar team objective (not NSGA-II)",
               "status": "COMPLETED", "optimizer_seed": optimizer_seed, "env_config": env_config,
               "search_config": asdict(config), "fitness_seeds": fitness_seeds,
               "candidate_budget": config.generations*config.population,
               "fitness_simulation_budget": config.generations*config.population*len(fitness_seeds),
               "selected_fitness_reward": best_score, "selected_weights": best_weights.tolist(),
               "wall_seconds": time.perf_counter()-start,
               "selection": "best mean fitness reward; earliest candidate wins exact ties",
               "replay_type": "dynamic priority policy executed online with common full-engine dispatcher/shield; not a fixed schedule replay"}
    (output_dir/"selected_policy.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def evaluate_priority(weights: list[float], env_config: dict[str, Any], seeds: list[int],
                      simulator: Callable) -> list[dict[str, Any]]:
    rows = []
    for seed in seeds:
        started = time.perf_counter()
        result = simulator({**env_config, "seed": seed, "fidelity": "full", "shield": True},
                           policy=priority_policy(weights), trace=False)
        rows.append({"scenario_seed": seed, "wall_seconds": time.perf_counter()-started, **result_row(result)})
    return rows
