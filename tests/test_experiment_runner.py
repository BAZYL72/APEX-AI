import numpy as np
import pytest
from experiments.experiment_runner import ExperimentRunner, REQUIRED_COLUMNS, execute_run, validate_payload


def test_results_reconstruct_and_budget(experiment_config):
    runner = ExperimentRunner(experiment_config)
    frame = runner.run_experiment('main_comparison', progress=False)
    assert not runner.failed and len(frame) == 6
    assert set(REQUIRED_COLUMNS).issubset(frame)
    assert frame.valid.all() and (frame.evaluations == 12).all()
    assert (frame.best_value != frame.best_lap_time).all()
    assert len(runner.validate_experiment('main_comparison')) == 6
    for spec in runner.combinations('main_comparison'):
        record, history, genes = runner.paths(spec)
        assert record.exists()
        with np.load(history) as h:
            assert np.array_equal(h['evaluations'], np.arange(1,13))
            assert np.all(np.diff(h['best_so_far']) <= 0)
        with np.load(genes) as g:
            assert g['genes'].shape == (24,)


def test_tampered_payload_rejected(experiment_config):
    runner = ExperimentRunner(experiment_config)
    spec = runner.combinations('main_comparison')[0]
    payload = execute_run(spec)
    payload['row']['best_lap_time'] += 1
    with pytest.raises(ValueError, match='reconstruction'):
        validate_payload(spec, **payload)

@pytest.mark.parametrize('mode',['reject','penalty','repair'])
def test_validity_and_repaired_effective_genes(experiment_config,monkeypatch,mode):
    from experiments import experiment_runner as module
    runner = ExperimentRunner(experiment_config)
    spec = runner.make_spec('smoke','circle','genetic','forced_candidate',105,mode=mode,budget=1)
    class CandidateOnly:
        def __init__(self,fitness,n,budget,seed,config):
            self.fitness = fitness
            self.history = []
        def optimise(self):
            genes = np.ones(24)
            genes[0] = -1
            value = self.fitness(genes)
            self.history = [(1,value)]
            return self.fitness.last_effective_genes.copy(),value
    monkeypatch.setitem(module.METHODS,'genetic',CandidateOnly)
    payload = execute_run(spec)
    row = payload['row']
    assert row['valid'] == (mode=='repair')
    assert (row['best_lap_time'] is not None) == row['valid']
    assert (row['improvement_pct'] is not None) == row['valid']
    if mode=='reject':
        assert row['best_value'] is None
    validate_payload(spec,**payload)


def test_objects_are_fresh(experiment_config):
    from experiments.experiment_runner import objects_for
    spec = ExperimentRunner(experiment_config).combinations('main_comparison')[0]
    first,second = objects_for(spec),objects_for(spec)
    assert all(a is not b for a,b in zip(first,second))
    first[2](np.zeros(24))
    assert first[2].evaluations==1 and second[2].evaluations==0
