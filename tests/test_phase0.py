import numpy as np
import pytest
from apexline.track import Track, Path
from surrogate_fitness import StubFitness
from apexline.optimisers.base import Optimiser


def test_track_contract_shapes_and_centreline():
    t = Track.circle()
    p = t.path_from_offsets(np.zeros(24))
    assert isinstance(p, Path)
    for name in ('x', 'y', 'ds', 's', 'kappa', 'u'):
        assert getattr(p, name).shape == (360,)
    np.testing.assert_allclose(p.x, t.x)
    np.testing.assert_allclose(p.y, t.y)
    assert t.violations(p) == 0
    assert p.length == pytest.approx(2 * np.pi * 100, rel=1e-4)


def test_gene_sign_and_periodic_closure():
    t = Track.circle()
    center = t.path_from_offsets(np.zeros(24))
    inside = t.path_from_offsets(np.ones(24))
    outside = t.path_from_offsets(-np.ones(24))
    assert inside.length < center.length < outside.length
    assert np.all(np.abs(inside.u) <= 1.0)
    assert np.hypot(inside.x[0]-inside.x[-1], inside.y[0]-inside.y[-1]) < 2.0


def test_stub_fitness_deterministic_and_counts_invalid_calls():
    t = Track.circle()
    f = StubFitness(t)
    genes = np.zeros(24)
    v1 = f(genes)
    v2 = f(genes)
    assert v1 == v2
    assert np.isfinite(v1)
    assert f(np.full(24, 1.5)) == float('inf')
    assert f.evaluations == 3


def test_invalid_gene_shape():
    with pytest.raises(ValueError):
        Track.circle().path_from_offsets(np.zeros(23))


class DummyOptimiser(Optimiser):
    def optimise(self):
        while self.budget_left() and not self.stop_event.is_set():
            self.evaluate(self.rng.normal(0, 0.1, self.n))
        return self.best_genes, self.best_value


def test_optimiser_budget_seed_history_and_callback():
    outcomes = []
    for _ in range(2):
        fitness = StubFitness(Track.circle())
        updates = []
        optimiser = DummyOptimiser(fitness, n=24, budget=12, seed=42,
                                   progress_callback=lambda e, b: updates.append((e, b)))
        genes, value = optimiser.optimise()
        outcomes.append((genes, value))
        assert fitness.evaluations == 12
        assert len(optimiser.history) == 12
        assert updates == optimiser.history
        assert optimiser.history[-1][0] == 12
    np.testing.assert_array_equal(outcomes[0][0], outcomes[1][0])
    assert outcomes[0][1] == outcomes[1][1]
