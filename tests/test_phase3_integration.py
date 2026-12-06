import pytest
from experiments.experiment_runner import ExperimentRunner
from experiments.stats import analyze


def test_real_track_all_studies_and_analysis(experiment_config,tmp_path):
    experiment_config.update(tracks=['spielberg'],final_seeds=[105])
    runner = ExperimentRunner(experiment_config)
    for experiment,count in [('main_comparison',3),('constraints',3),('ga_operators',5)]:
        frame = runner.run_experiment(experiment,progress=False)
        assert len(frame) == count and not runner.failed
        assert frame.valid.all() and (frame.evaluations==12).all()
    tables = analyze(runner,tmp_path/'tables',full=False)
    assert len(tables['significance']) == 3
    assert (tables['significance'].status=='unavailable').all()
    with pytest.raises(ValueError,match='Mandatory'):
        runner.validate_experiment('main_comparison',full=True)
