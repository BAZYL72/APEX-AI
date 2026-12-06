import pandas as pd
import pytest
from experiments import experiment_runner as module
from experiments.experiment_runner import ExperimentRunner


def test_resume_partial_corrupt_and_changed_configuration(experiment_config):
    runner = ExperimentRunner(experiment_config)
    specs = runner.combinations('main_comparison')[:2]
    runner.run_jobs(specs[:1], progress=False)
    runner.run_jobs(specs, progress=False)
    assert runner.resumed == 1 and runner.completed_now == 1
    preserved = runner.paths(specs[0])[0].read_bytes()
    runner.paths(specs[1])[2].write_bytes(b'corrupt')
    runner.run_jobs(specs, progress=False)
    assert runner.resumed == 1 and runner.completed_now == 1
    assert runner.paths(specs[0])[0].read_bytes() == preserved
    assert list((runner.output/'quarantine').iterdir())
    runner.run_jobs(specs, progress=False)
    assert runner.resumed == 2 and runner.completed_now == 0
    with pytest.raises(FileExistsError):
        runner.run_jobs(specs, resume=False, progress=False)
    changed = runner.make_spec('main_comparison','circle','genetic','baseline',105,budget=13)
    assert changed['run_id'] != specs[0]['run_id']
    runner.run_jobs([changed], progress=False)
    assert runner.paths(specs[0])[0].read_bytes() == preserved
    assert list((runner.output/'archives').iterdir())


def test_failure_preserves_completed_and_retry(experiment_config, monkeypatch):
    runner = ExperimentRunner(experiment_config)
    specs = runner.combinations('main_comparison')[:2]
    original = module.execute_run
    def failing(spec):
        if spec == specs[1]:
            raise RuntimeError('injected interruption')
        return original(spec)
    monkeypatch.setattr(module, 'execute_run', failing)
    frame = runner.run_jobs(specs, progress=False)
    assert len(frame) == 1 and len(runner.failed) == 1
    monkeypatch.setattr(module, 'execute_run', original)
    frame = runner.run_jobs(specs, progress=False)
    assert len(frame) == 2 and not runner.failed and runner.resumed == 1
    assert not frame.run_id.duplicated().any()


def test_csv_corruption_detected_and_rebuilt(experiment_config):
    runner = ExperimentRunner(experiment_config)
    runner.run_experiment('main_comparison', progress=False)
    path = runner.output/'main_comparison.csv'
    frame = pd.read_csv(path)
    frame.loc[0, 'best_lap_time'] += 3
    frame.to_csv(path,index=False)
    with pytest.raises(ValueError, match='CSV metric'):
        runner.validate_experiment('main_comparison')
    runner.run_experiment('main_comparison', progress=False)
    assert runner.completed_now == 0 and runner.resumed == 6
    assert len(runner.validate_experiment('main_comparison')) == 6
