"""Development-only tuning followed by an immutable pre-final configuration freeze."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import yaml
from apexline.data_loader import ROOT
from experiments.experiment_config import CONFIG_NAMES, CORE_FILES, UniqueLoader, digest, current_snapshot, read_experiment_config
from experiments.experiment_runner import ExperimentRunner, atomic_json, atomic_bytes
from experiments.stats import summarize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',default=str(ROOT/'configs/experiments.yaml'))
    args = parser.parse_args()
    config_path = Path(args.config)
    config = read_experiment_config(config_path)
    frozen_path = ROOT/'results/phase3_validation/frozen_config.json'
    if frozen_path.exists() or config.get('frozen_config'):
        raise FileExistsError('Configurations are already frozen; preserve this study.')
    if config['development_seeds'] != list(range(100,105)):
        raise ValueError('This tuning design requires development seeds 100..104.')
    candidates = yaml.load((ROOT/'configs/tuning.yaml').read_text(),Loader=UniqueLoader)
    if set(candidates) != set(CONFIG_NAMES) or any(len(v)!=5 for v in candidates.values()):
        raise ValueError('Exactly five configurations per method are required.')
    runner = ExperimentRunner(config)
    specs = [runner.make_spec('tuning','spielberg',method,variant,seed,settings=settings)
             for method, variants in candidates.items() for variant,settings in variants.items()
             for seed in config['development_seeds']]
    frame = runner.run_jobs(specs,resume=True)
    if runner.failed or len(frame)!=75:
        raise RuntimeError('Tuning incomplete; resume before freezing.')
    for spec in specs:
        runner.read_completed(spec)
    summary = summarize(frame,['method','variant'])
    summary['selected'] = False
    selected = {}
    for method in CONFIG_NAMES:
        ranked = summary[summary.method==method].sort_values(['valid_rate','median_lap_time','variant'],ascending=[False,True,True],na_position='last')
        winner = ranked.iloc[0]
        if winner.valid_runs == 0:
            raise ValueError(f'No valid tuning results for {method}.')
        selected[method] = str(winner.variant)
        summary.loc[ranked.index[0],'selected'] = True
        settings = next(s['algorithm_config'] for s in specs if s['method']==method and s['variant']==winner.variant)
        atomic_bytes(ROOT/'configs'/f'{CONFIG_NAMES[method]}.yaml',yaml.safe_dump(settings,sort_keys=False).encode())
    atomic_bytes(ROOT/'results/tables/tuning_summary.csv',summary.to_csv(index=False).encode())
    snapshot = current_snapshot()
    freeze = {'created_utc':datetime.now(timezone.utc).isoformat(), 'config_hash':digest(snapshot),
              'snapshot':snapshot, 'selected_variants':selected, 'budget':config['budget'],
              'development_seeds':config['development_seeds'], 'final_seeds':config['final_seeds'],
              'selection_rule':'Highest validity rate, then lowest median valid raw lap time, then variant name.',
              'tuning_run_ids':[s['run_id'] for s in specs]}
    atomic_json(frozen_path,freeze)
    config['frozen_config'] = 'results/phase3_validation/frozen_config.json'
    atomic_bytes(config_path,yaml.safe_dump(config,sort_keys=False).encode())
    destination = ROOT/'results/phase3_validation/frozen_sources'
    for relative in CORE_FILES + ['experiments/run_experiments.py','experiments/benchmark_experiments.py','experiments/tune_experiments.py','experiments/stats.py','experiments/validate_phase3.py','requirements-lock.txt']:
        target = destination/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/relative,target)
    for source in (ROOT/'configs').glob('*.yaml'):
        target = destination/'configs'/source.name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,target)
    print(summary.to_string(index=False))
    print('Frozen before final runs:',freeze['config_hash'],flush=True)


if __name__ == '__main__':
    main()

