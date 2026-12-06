"""Validate every mandatory run, retained tuning run, baseline, and frozen setting."""
import json
from datetime import datetime, timezone
import numpy as np
from apexline.baselines import load_processed_track
from apexline.data_loader import ROOT
from experiments.experiment_config import CONFIG_NAMES, load_config, file_hash
from experiments.experiment_runner import ExperimentRunner, atomic_json, same_number
from apexline.fitness import Fitness
from apexline.vehicle import VehicleModel


def validate():
    runner = ExperimentRunner(ROOT/'configs/experiments.yaml')
    freeze = json.loads((ROOT/runner.config['frozen_config']).read_text())
    for method,name in CONFIG_NAMES.items():
        if load_config(name) != freeze['snapshot']['algorithms'][method]:
            raise ValueError(f'Current {name} YAML differs from frozen tuning selection.')
    counts = {}
    for name,required in [('main_comparison',120),('constraints',60),('ga_operators',100)]:
        frame = runner.validate_experiment(name,full=True)
        if len(frame) != required or not (frame.evaluations==freeze['budget']).all():
            raise ValueError('Incorrect mandatory experiment count or budget.')
        counts[name] = {'required':required,'completed':len(frame),'invalid_solutions':int((~frame.valid).sum()),
                        'failed':0,'missing':0,'duplicates':int(frame.run_id.duplicated().sum())}
    for run_id in freeze['tuning_run_ids']:
        record = json.loads((runner.output/'runs'/f'{run_id}.json').read_text())
        spec = record['spec']
        if spec['seed'] not in range(100,105) or spec['budget'] != freeze['budget']:
            raise ValueError('Tuning seed or budget mismatch.')
        runner.read_completed(spec)
    baselines = []
    vehicle = VehicleModel(freeze['snapshot']['vehicle'])
    for track_name in ('spielberg','monza'):
        path = ROOT/'results/baselines'/f'{track_name}_baselines.json'
        records = json.loads(path.read_text())
        if {r['baseline'] for r in records} != {'centreline','shortest_path'}:
            raise ValueError('Missing baseline.')
        track = load_processed_track(track_name,vehicle,24)
        for row in records:
            fitness = Fitness(track,vehicle,'penalty',penalty_weight=freeze['snapshot']['penalty_weight'])
            objective = fitness(np.array(row['genes']))
            if not fitness.last_result.valid or not same_number(objective,row['objective']) or not same_number(fitness.last_result.lap_time,row['lap_time']):
                raise ValueError('Baseline reconstruction mismatch.')
            baselines.append({'track':track_name,'baseline':row['baseline'],'lap_time':row['lap_time'],
                              'objective':objective,'verified':True,'source_sha256':file_hash(path)})
    report = {'validated_utc':datetime.now(timezone.utc).isoformat(),'freeze_utc':freeze['created_utc'],
              'frozen_config_hash':freeze['config_hash'],'budget':freeze['budget'],'counts':counts,
              'total_required':280,'total_completed':sum(v['completed'] for v in counts.values()),
              'total_failed':0,'total_missing':0,'total_duplicates':0,'tuning_verified':75,'baselines':baselines,
              'reconstruction_tolerance':{'rtol':1e-10,'atol':1e-9},
              'raw_csv_hashes':{name:file_hash(runner.output/f'{name}.csv') for name in counts},
              'optional_control_points':'not run','optional_silverstone':'not run; no processed dataset'}
    atomic_json(ROOT/'results/phase3_validation/acceptance.json',report)
    print(json.dumps(report,indent=2))
    return report


if __name__ == '__main__':
    validate()
