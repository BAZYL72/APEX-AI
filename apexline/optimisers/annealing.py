"""Simulated annealing with counted temperature calibration and geometric cooling."""
import numpy as np
from apexline.configuration import load_config, number
from apexline.optimisers.base import Optimiser, OptimisationStopped


class SimulatedAnnealing(Optimiser):
    def __init__(self, fitness, n, budget, seed, progress_callback=None, stop_event=None, *, config=None):
        super().__init__(fitness, n, budget, seed, progress_callback, stop_event)
        self.config = load_config('annealing', config)
        number('neighbour_sigma', self.config['neighbour_sigma'])
        number('modified_genes', self.config['modified_genes'], 1, integer=True)
        number('calibration_samples', self.config['calibration_samples'], 0, integer=True)
        for key in ('initial_acceptance', 'final_temperature_ratio'):
            number(key, self.config[key], np.finfo(float).eps, 1 - np.finfo(float).eps)
        number('fallback_temperature', self.config['fallback_temperature'], np.finfo(float).eps)
        self.initial_temperature = self.config['fallback_temperature']
        self.alpha = 1.0
        self.temperatures = []
        self.current_genes = None
        self.current_value = float('inf')
        self.calibration_evaluations = 0

    @staticmethod
    def acceptance_probability(current, candidate, temperature):
        if not np.isfinite(candidate):
            return 0.0
        if candidate <= current or not np.isfinite(current):
            return 1.0
        return float(np.exp(-(candidate - current) / max(temperature, np.finfo(float).tiny)))

    def optimise(self):
        try:
            return self._search()
        except OptimisationStopped:
            return self.result()

    def _search(self):
        if not self.can_evaluate():
            return self.result()
        self.current_value = self.evaluate(np.zeros(self.n))
        self.current_genes = self.last_effective_genes.copy()
        start_genes, start_value = self.current_genes.copy(), self.current_value
        worsening = []
        # Reserve at least half a small remaining budget for the annealing search.
        samples = min(self.config['calibration_samples'], self.budget_left() // 2)
        for _ in range(samples):
            if not self.can_evaluate():
                break
            candidate = self.neighbour(start_genes, self.config['neighbour_sigma'], self.config['modified_genes'])
            value = self.evaluate(candidate)
            self.calibration_evaluations += 1
            if np.isfinite(value) and np.isfinite(start_value) and value > start_value:
                worsening.append(value - start_value)
        if worsening:
            self.initial_temperature = -float(np.mean(worsening)) / np.log(self.config['initial_acceptance'])
        steps = self.budget_left()
        self.alpha = self.config['final_temperature_ratio'] ** (1 / max(1, steps - 1))
        step = 0
        while self.can_evaluate():
            temperature = self.initial_temperature * self.alpha ** step
            self.temperatures.append(temperature)
            candidate = self.neighbour(self.current_genes, self.config['neighbour_sigma'], self.config['modified_genes'])
            value = self.evaluate(candidate)
            probability = self.acceptance_probability(self.current_value, value, temperature)
            if probability == 1 or self.rng.random() < probability:
                self.current_genes = self.last_effective_genes.copy()
                self.current_value = value
            step += 1
        return self.result()
