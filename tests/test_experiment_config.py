from copy import deepcopy
import pytest
from experiments.experiment_config import read_experiment_config, OPERATORS
from experiments.experiment_runner import ExperimentRunner

@pytest.mark.parametrize('key,value', [('budget',0),('budget',True),('parallel_workers',0),('n_control_points',2),('final_seeds',[100]),('final_seeds',[1,1]),('tracks',['unknown']),('methods',['GA']),('constraint_mode','unknown')])
def test_bad_config(experiment_config,key,value):
    experiment_config[key] = value
    with pytest.raises((ValueError, TypeError)):
        read_experiment_config(experiment_config)


def test_duplicate_yaml(tmp_path):
    path = tmp_path/'bad.yaml'
    path.write_text('budget: 10\nbudget: 20\n')
    with pytest.raises(ValueError,match='Duplicate'):
        read_experiment_config(path)


def test_exact_matrices_and_ofat(experiment_config):
    experiment_config.update(tracks=['spielberg','monza'],final_seeds=list(range(20)))
    runner = ExperimentRunner(experiment_config)
    for name,count in [('main_comparison',120),('constraints',60),('ga_operators',100)]:
        specs = runner.combinations(name)
        assert len(specs) == len({s['run_id'] for s in specs}) == count
    specs = runner.combinations('ga_operators')[:5]
    baseline = specs[0]['algorithm_config']
    for spec in specs[1:]:
        differences = {k:v for k,v in spec['algorithm_config'].items() if baseline[k] != v}
        assert differences == OPERATORS[spec['variant']]
    with pytest.raises(ValueError):
        runner.make_spec('ga_operators','spielberg','genetic','bad',0)

@pytest.mark.parametrize('key,value',[('budget',-1),('methods',[]),('final_seeds',[-1]),('final_seeds',[True]),('parallel_workers',1.5)])
def test_additional_invalid_values(experiment_config,key,value):
    experiment_config[key]=value
    with pytest.raises((ValueError,TypeError)):
        read_experiment_config(experiment_config)


def test_missing_fields(experiment_config):
    del experiment_config['tracks']
    with pytest.raises(ValueError,match='Missing'):
        read_experiment_config(experiment_config)
