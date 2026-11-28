"""Seed-level estimates for simulator outputs, with explicit sample sizes."""
from __future__ import annotations

import math
from typing import Iterable
import numpy as np


def mean_ci(values: Iterable[float], *, seed: int = 829173, draws: int = 10000) -> dict:
    values = np.asarray(list(values), dtype=float)
    finite = values[np.isfinite(values)]
    result = {'n_total': int(len(values)), 'n_finite': int(len(finite)),
              'estimand': 'arithmetic mean across scenario replicates',
              'method': 'percentile bootstrap of independent scenario seeds',
              'draws': draws, 'analysis_seed': seed}
    if not len(finite):
        return {**result, 'mean': None, 'ci95': [None, None]}
    if len(finite) == 1:
        return {**result, 'mean': float(finite[0]), 'ci95': [None, None],
                'limitation': 'one replicate does not estimate scenario uncertainty'}
    rng = np.random.default_rng(seed)
    samples = finite[rng.integers(0, len(finite), size=(draws, len(finite)))].mean(axis=1)
    return {**result, 'mean': float(finite.mean()),
            'ci95': np.quantile(samples, [.025, .975]).tolist()}


def paired_difference(left: Iterable[float], right: Iterable[float], **kwargs) -> dict:
    left, right = np.asarray(list(left), float), np.asarray(list(right), float)
    if left.shape != right.shape:
        raise ValueError('Paired vectors must have the same shape and seed order')
    result = mean_ci(left-right, **kwargs)
    result['estimand'] = 'mean paired difference left minus right, matched scenario seeds'
    return result


def ratio_ci(numerators: Iterable[float], exposures: Iterable[float], *, scale: float = 1000,
             seed: int = 829173, draws: int = 10000) -> dict:
    numerators, exposures = np.asarray(list(numerators), float), np.asarray(list(exposures), float)
    if numerators.shape != exposures.shape or not len(exposures):
        raise ValueError('Count/exposure vectors must have the same nonzero length')
    if (not np.isfinite(numerators).all() or not np.isfinite(exposures).all()
            or (numerators < 0).any() or (exposures < 0).any() or exposures.sum() <= 0):
        raise ValueError('Finite nonnegative counts and positive total exposure required')
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(exposures), size=(draws, len(exposures)))
    ns, es = numerators[indices].sum(1), exposures[indices].sum(1)
    observed = scale * float(numerators.sum()) / float(exposures.sum())
    estimates = scale * ns[es > 0] / es[es > 0]
    result = {'n_scenario_seeds': len(exposures), 'events': float(numerators.sum()),
              'exposure': float(exposures.sum()), 'rate': observed, 'rate_scale': scale,
              'ci95': np.quantile(estimates, [.025, .975]).tolist(),
              'method': 'whole-seed bootstrap, recomputed ratio of sums',
              'analysis_seed': seed, 'draws': draws}
    if numerators.sum() == 0:
        result['limitation'] = 'Empirical bootstrap degenerates at zero; this is not proof of zero risk.'
        result['poisson_upper95_if_assumed'] = scale * -math.log(.05) / float(exposures.sum())
        result['upper_bound_assumptions'] = 'homogeneous Poisson process, independent exposure units'
    return result
