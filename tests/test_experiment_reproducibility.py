import numpy as np
from experiments.experiment_runner import ExperimentRunner


def test_serial_parallel_exact_reproducibility(experiment_config, tmp_path):
    serial = ExperimentRunner(experiment_config)
    first = serial.run_experiment('main_comparison', progress=False)
    experiment_config.update(parallel_workers=2, output_dir=str(tmp_path/'parallel'))
    parallel = ExperimentRunner(experiment_config)
    second = parallel.run_experiment('main_comparison', progress=False)
    assert not parallel.failed
    for column in ['run_id','best_value','best_lap_time','evaluations','valid']:
        assert first[column].equals(second[column])
    for spec in serial.combinations('main_comparison'):
        for index in (1,2):
            with np.load(serial.paths(spec)[index]) as a, np.load(parallel.paths(spec)[index]) as b:
                for key in a.files:
                    assert np.array_equal(a[key],b[key])
