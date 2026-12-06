"""Configurable genetic algorithm with actual-call budgeting and effective genes."""
import numpy as np
from apexline.configuration import load_config, number
from apexline.optimisers.base import Optimiser, OptimisationStopped


class GeneticAlgorithm(Optimiser):
    def __init__(self, fitness, n, budget, seed, progress_callback=None, stop_event=None, *, config=None):
        super().__init__(fitness, n, budget, seed, progress_callback, stop_event)
        self.config = load_config('ga', config)
        settings = self.config
        number('population_size', settings['population_size'], 1, integer=True)
        number('tournament_size', settings['tournament_size'], 1, settings['population_size'], integer=True)
        number('elitism', settings['elitism'], 0, settings['population_size'], integer=True)
        if settings['elitism'] == settings['population_size']:
            raise ValueError('elitism must leave at least one offspring slot.')
        for key in ('initial_sigma', 'blend_alpha', 'mutation_sigma', 'minimum_mutation_sigma'):
            number(key, settings[key])
        if settings['minimum_mutation_sigma'] > settings['mutation_sigma']:
            raise ValueError('minimum_mutation_sigma must not exceed mutation_sigma.')
        for key in ('mutation_rate', 'crossover_rate'):
            number(key, settings[key], 0, 1)
        if settings['selection'] not in ('tournament', 'roulette'):
            raise ValueError('selection must be tournament or roulette.')
        if settings['crossover'] not in ('uniform', 'blend'):
            raise ValueError('crossover must be uniform or blend.')
        if not isinstance(settings['decreasing_mutation'], bool):
            raise ValueError('decreasing_mutation must be boolean.')
        self.population = []
        self.values = []
        self.generation = 0

    def select_index(self, values):
        values = np.asarray(values)
        if self.config['selection'] == 'tournament':
            indices = self.rng.choice(len(values), min(len(values), self.config['tournament_size']), replace=False)
            return int(indices[np.argmin(values[indices])])
        # Equal objectives share their rank weight, including all-infinite populations.
        _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
        preceding = np.r_[0, np.cumsum(counts[:-1])]
        rank_weights = len(values) - preceding - (counts - 1) / 2
        weights = rank_weights[inverse]
        return int(self.rng.choice(len(values), p=weights / weights.sum()))

    def crossover(self, first, second):
        if self.rng.random() >= self.config['crossover_rate']:
            return first.copy()
        if self.config['crossover'] == 'uniform':
            return np.where(self.rng.random(self.n) < 0.5, first, second)
        distance = np.abs(first - second)
        extension = self.config['blend_alpha'] * distance
        return np.clip(self.rng.uniform(np.minimum(first, second) - extension,
                                        np.maximum(first, second) + extension), -1, 1)

    def mutation_sigma(self, generation):
        sigma = self.config['mutation_sigma']
        if self.config['decreasing_mutation']:
            offspring = self.config['population_size'] - self.config['elitism']
            generations = max(1, int(np.ceil(max(0, self.budget - self.config['population_size']) / offspring)))
            sigma = max(self.config['minimum_mutation_sigma'], sigma * (1 - generation / generations))
        return sigma

    def mutate(self, genes, generation):
        candidate = genes.copy()
        mask = self.rng.random(self.n) < self.config['mutation_rate']
        candidate[mask] += self.rng.normal(0, self.mutation_sigma(generation), int(mask.sum()))
        return np.clip(candidate, -1, 1)

    def optimise(self):
        try:
            return self._search()
        except OptimisationStopped:
            return self.result()

    def _search(self):
        size = self.config['population_size']
        while len(self.population) < size and self.can_evaluate():
            genes = np.zeros(self.n) if not self.population else np.clip(self.rng.normal(0, self.config['initial_sigma'], self.n), -1, 1)
            value = self.evaluate(genes)
            self.population.append(self.last_effective_genes.copy())
            self.values.append(value)
        while self.can_evaluate():
            order = np.argsort(self.values, kind='stable')
            elites = order[:self.config['elitism']]
            next_population = [self.population[i].copy() for i in elites]
            next_values = [self.values[i] for i in elites]
            while len(next_population) < size and self.can_evaluate():
                first = self.population[self.select_index(self.values)]
                second = self.population[self.select_index(self.values)]
                candidate = self.mutate(self.crossover(first, second), self.generation)
                value = self.evaluate(candidate)
                next_population.append(self.last_effective_genes.copy())
                next_values.append(value)
            self.population, self.values = next_population, next_values
            self.generation += 1
        return self.result()
