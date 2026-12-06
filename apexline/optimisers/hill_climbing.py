"""Random-restart hill climbing with strict improvement acceptance."""
import numpy as np
from apexline.configuration import load_config, number
from apexline.optimisers.base import Optimiser, OptimisationStopped


class HillClimbing(Optimiser):
    def __init__(self, fitness, n, budget, seed, progress_callback=None, stop_event=None, *, config=None):
        super().__init__(fitness, n, budget, seed, progress_callback, stop_event)
        self.config = load_config('hill_climbing', config)
        for key in ('initial_sigma', 'neighbour_sigma'):
            number(key, self.config[key])
        for key in ('modified_genes', 'stagnation_threshold'):
            number(key, self.config[key], 1, integer=True)
        self.restarts = 0
        self.current_genes = None
        self.current_value = float('inf')
        self.accepted_values = []

    def optimise(self):
        try:
            return self._search()
        except OptimisationStopped:
            return self.result()

    def _search(self):
        stagnant = 0
        while self.can_evaluate():
            if self.current_genes is None or stagnant >= self.config['stagnation_threshold']:
                genes = np.zeros(self.n) if self.current_genes is None else np.clip(self.rng.normal(0, self.config['initial_sigma'], self.n), -1, 1)
                if self.current_genes is not None:
                    self.restarts += 1
                self.current_value = self.evaluate(genes)
                self.current_genes = self.last_effective_genes.copy()
                stagnant = 0
                continue
            candidate = self.neighbour(self.current_genes, self.config['neighbour_sigma'], self.config['modified_genes'])
            value = self.evaluate(candidate)
            if value < self.current_value:
                self.current_value = value
                self.current_genes = self.last_effective_genes.copy()
                self.accepted_values.append((self.restarts, value))
                stagnant = 0
            else:
                stagnant += 1
        return self.result()
