"""Run reproducible Phase 3 batches, smoke checks, or full artifact validation."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from experiments.experiment_config import read_experiment_config, EXPERIMENTS
from experiments.experiment_runner import ExperimentRunner, atomic_json
from apexline.data_loader import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT / 'configs/experiments.yaml'))
    parser.add_argument('--experiment', choices=['all', 'main', *EXPERIMENTS], default='all')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--workers', type=int)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--validate', action='store_true')
    args = parser.parse_args()
    config = read_experiment_config(args.config)
    if args.workers is not None:
        config['parallel_workers'] = args.workers
    if args.smoke:
        config.update(budget=12, final_seeds=[105], tracks=['circle', 'spielberg'],
                      output_dir='results/phase3_validation/smoke', frozen_config=None)
        config['experiments'] = {name: name == 'main_comparison' for name in EXPERIMENTS}
    runner = ExperimentRunner(config)
    selected = 'main_comparison' if args.experiment == 'main' else args.experiment
    names = [name for name in EXPERIMENTS if config['experiments'][name]] if selected == 'all' else [selected]
    if args.validate:
        for name in names:
            frame = runner.validate_experiment(name, full=not args.smoke)
            print(f'{name}: {len(frame)} reconstructed and validated combinations', flush=True)
        return
    started = datetime.now(timezone.utc).isoformat()
    counts = {}
    for name in names:
        frame = runner.run_experiment(name, resume=args.resume)
        counts[name] = {'completed': len(frame), 'new': runner.completed_now,
                        'resumed': runner.resumed, 'failed': len(runner.failed)}
        if runner.failed:
            raise SystemExit(f'{name} has failed runs. Completed artifacts were preserved.')
    atomic_json(runner.output / 'batch_status.json',
                {'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(), 'experiments': counts})


if __name__ == '__main__':
    main()
