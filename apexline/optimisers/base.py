"""Seeded optimisation with one counted call per evaluated candidate."""
from abc import ABC, abstractmethod
import threading
import numpy as np
from apexline.configuration import number


class OptimisationStopped(RuntimeError):
    """A stop request detected immediately before a fitness call."""


class Optimiser(ABC):
    def __init__(self, fitness, n: int, budget: int, seed: int,
                 progress_callback=None, stop_event=None):
        number('n', n, 1, integer=True)
        number('budget', budget, 0, integer=True)
        if fitness.evaluations != 0:
            raise ValueError('Each optimiser requires a fresh fitness with zero evaluations.')
        self.fitness, self.n, self.budget = fitness, int(n), int(budget)
        self.rng = np.random.default_rng(seed)
        self.progress_callback = progress_callback
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.history = []
        self.best_genes = None
        self.best_value = float('inf')
        self.last_effective_genes = None

    def budget_left(self) -> int:
        return self.budget - self.fitness.evaluations

    def can_evaluate(self) -> bool:
        return self.budget_left() > 0 and not self.stop_event.is_set()

    def evaluate(self, genes: np.ndarray) -> float:
        if self.stop_event.is_set():
            raise OptimisationStopped('Stop requested.')
        if self.budget_left() <= 0:
            raise RuntimeError('Evaluation budget exhausted.')
        candidate = np.asarray(genes, dtype=float)
        if candidate.shape != (self.n,) or not np.isfinite(candidate).all():
            raise ValueError(f'Expected finite genes with shape ({self.n},).')
        candidate = np.clip(candidate, -1, 1)
        value = float(self.fitness(candidate))
        if not np.isfinite(value):
            value = float('inf')
        effective = getattr(self.fitness, 'last_effective_genes', candidate)
        self.last_effective_genes = candidate.copy() if effective is None else np.array(effective, copy=True)
        if self.best_genes is None or value < self.best_value:
            self.best_genes = self.last_effective_genes.copy()
            self.best_value = value
        entry = (self.fitness.evaluations, self.best_value)
        self.history.append(entry)
        if self.progress_callback is not None:
            self.progress_callback(*entry)
        return value

    def neighbour(self, genes, sigma, modified_genes):
        candidate = genes.copy()
        indices = self.rng.choice(self.n, size=min(self.n, modified_genes), replace=False)
        candidate[indices] += self.rng.normal(0, sigma, len(indices))
        return np.clip(candidate, -1, 1)

    def result(self):
        return (None if self.best_genes is None else self.best_genes.copy(), self.best_value)

    @abstractmethod
    def optimise(self):
        """Return best effective genes and objective, or (None, inf) if no calls occurred."""
