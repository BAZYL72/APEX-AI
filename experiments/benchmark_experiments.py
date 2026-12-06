"""Benchmark full 1000-evaluation GA runs before selecting the final budget."""
import argparse
import pandas as pd
from apexline.data_loader import ROOT
from experiments.experiment_config import read_experiment_config
from experiments.experiment_runner import ExperimentRunner, atomic_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT / 'configs/experiments.yaml'))
    args = parser.parse_args()
    config = read_experiment_config(args.config)
    config.update(output_dir='results/phase3_validation/benchmark_runs', parallel_workers=1, frozen_config=None)
    runner = ExperimentRunner(config)
    specs = [runner.make_spec('benchmark', track, 'genetic', 'baseline', 100, budget=1000) for track in ('spielberg', 'monza')]
    frame = runner.run_jobs(specs, resume=True)
    if runner.failed:
        raise RuntimeError('Benchmark failed.')
    frame['ms_per_evaluation'] = frame.runtime_s * 1000 / frame.evaluations
    frame['estimated_5000_s'] = frame.runtime_s * 5
    # Mandatory suite has 220 Spielberg runs and 60 Monza runs.
    timings = frame.set_index('track').estimated_5000_s
    frame['estimated_full_suite_serial_s_at_5000'] = 220 * timings['spielberg'] + 60 * timings['monza']
    frame['estimated_full_suite_ideal_two_workers_s_at_5000'] = frame.estimated_full_suite_serial_s_at_5000 / 2
    path = ROOT / 'results/phase3_validation/benchmark.csv'
    if path.exists():
        raise FileExistsError('Benchmark report already exists; preserve it before creating another measurement.')
    atomic_bytes(path, frame.to_csv(index=False).encode())
    print(frame[['track','runtime_s','evaluations','ms_per_evaluation','estimated_5000_s',
                 'estimated_full_suite_serial_s_at_5000']].to_string(index=False))


if __name__ == '__main__':
    main()
