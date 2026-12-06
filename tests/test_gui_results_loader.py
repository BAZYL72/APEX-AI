import json
from pathlib import Path
import shutil
import numpy as np
import pytest
from apexline.gui.models import RunRequest,centreline
from apexline.gui.results_loader import ResultsLoader,save_results


@pytest.mark.parametrize('track',['spielberg','monza'])
@pytest.mark.parametrize('method',['genetic','hill_climbing','annealing'])
def test_phase3_saved_genes_reconstruct(track,method,phase3_runs):
    loader=ResultsLoader()
    choices=loader.discover(track,method,24,'penalty',0)
    assert choices and all(c['spec']['track']==track and c['spec']['method']==method for c in choices)
    result=loader.load(choices[0])
    assert result.row['valid'] and len(result.genes)==24
    assert result.trajectory.total_time==pytest.approx(choices[0]['row']['best_lap_time'],abs=1e-9)


def test_missing_corrupt_records(tmp_path,phase3_runs):
    loader=ResultsLoader()
    choice=loader.discover('spielberg','genetic',24,'penalty',0)[0]
    run_id=choice['spec']['run_id']
    for kind,suffix in [('runs','json'),('genes','npz'),('histories','npz')]:
        (tmp_path/kind).mkdir()
        shutil.copy2(phase3_runs/kind/f'{run_id}.{suffix}',tmp_path/kind/f'{run_id}.{suffix}')
    local=ResultsLoader(tmp_path)
    saved=local.discover('spielberg','genetic',seed=0)[0]
    (tmp_path/'genes'/f'{run_id}.npz').write_bytes(b'bad npz')
    with pytest.raises(ValueError,match='checksum'): local.load(saved)
    (tmp_path/'genes'/f'{run_id}.npz').unlink()
    with pytest.raises(FileNotFoundError): local.load(saved)
    assert loader.discover('spielberg','annealing',seed=4)==[]


def test_configuration_mismatch_and_missing_choice(monkeypatch,tmp_path,phase3_runs):
    import apexline.gui.results_loader as module
    loader=ResultsLoader()
    choice=loader.discover('spielberg','genetic',seed=0)[0]
    original=module.load_config
    def changed(name):
        config=original(name)
        if name=='vehicle': config['mu']+=.1
        return config
    monkeypatch.setattr(module,'load_config',changed)
    with pytest.raises(ValueError,match='simulator settings'): loader.load(choice)
    assert ResultsLoader(tmp_path,tmp_path).discover('monza','genetic')==[]


def test_export_unique_and_reload(tmp_path,phase3_runs):
    loader=ResultsLoader()
    result=loader.load(loader.discover('spielberg','genetic',seed=0)[0])
    baseline=centreline(RunRequest())
    one=save_results([baseline,result],tmp_path)
    two=save_results([baseline,result],tmp_path)
    assert one!=two and (one/'results.csv').exists()
    local=ResultsLoader(tmp_path/'empty',tmp_path)
    choices=local.discover('spielberg','genetic',seed=0)
    assert len(choices)==2
    loaded=local.load(choices[0])
    np.testing.assert_array_equal(loaded.genes,result.genes)
    assert loaded.row['best_lap_time']==result.row['best_lap_time']
    with np.load(next(one.glob('*genetic*.npz'))) as data:
        assert abs(data['cumulative_time_s'][-1]-result.trajectory.total_time)<1e-6


def test_saved_comparison_requires_matching_valid_seed(phase3_runs):
    loader=ResultsLoader()
    choices=loader.comparison_choices(RunRequest(method='all',seed=0))
    assert len(choices)==3 and {c['spec']['budget'] for c in choices}=={12}
    with pytest.raises(ValueError,match='No valid saved'): loader.comparison_choices(RunRequest(method='all',seed=4))
