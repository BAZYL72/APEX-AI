"""Test-only surrogate for geometry rejection and evaluation-count contracts."""

import numpy as np
from apexline.track import Track


class StubFitness:
    def __init__(self, track: Track):
        self.track = track
        self.evaluations = 0

    def __call__(self, genes: np.ndarray) -> float:
        # Every call counts, including a rejected candidate.
        self.evaluations += 1
        genes = np.asarray(genes, dtype=float)
        if genes.shape != (self.track.n_control_points,) or not np.all(np.isfinite(genes)):
            return float('inf')
        if np.any(np.abs(genes) > 1):
            return float('inf')
        try:
            path = self.track.path_from_offsets(genes)
        except ValueError:
            return float('inf')
        if self.track.violations(path) > 0:
            return float('inf')
        return float(np.sum(path.ds) + np.sum(np.abs(path.kappa)))
