from pathlib import Path
import pytest
from experiments.experiment_config import read_experiment_config
from experiments.experiment_runner import ExperimentRunner

@pytest.fixture
def experiment_config(tmp_path):
    c = read_experiment_config(Path(__file__).resolve().parents[1] / 'configs/experiments.yaml')
    c.update(tracks=['circle'], methods=['genetic','hill_climbing','annealing'], budget=12,
             final_seeds=[105,106], parallel_workers=1, frozen_config=None, output_dir=str(tmp_path/'raw'))
    return c


@pytest.fixture(scope='session')
def phase3_runs(tmp_path_factory):
    """Generate small real saved-run fixtures without relying on release outputs."""
    from apexline.gui.results_loader import ResultsLoader

    root = tmp_path_factory.mktemp('saved-run-fixtures')
    output = root / 'raw'
    config = read_experiment_config(Path(__file__).resolve().parents[1] / 'configs/experiments.yaml')
    config.update(tracks=['spielberg', 'monza'], methods=['genetic', 'hill_climbing', 'annealing'],
                  budget=12, final_seeds=[0], parallel_workers=1, frozen_config=None,
                  output_dir=str(output))
    config['experiments'] = {name: name == 'main_comparison' for name in config['experiments']}
    runner = ExperimentRunner(config)
    frame = runner.run_experiment('main_comparison', progress=False)
    assert len(frame) == 6 and not runner.failed

    original_init = ResultsLoader.__init__
    def init(self, raw_root=None, gui_root=None):
        original_init(self, raw_root or output, gui_root or root / 'gui')
    ResultsLoader.__init__ = init
    import atexit
    atexit.register(setattr, ResultsLoader, '__init__', original_init)
    return output
