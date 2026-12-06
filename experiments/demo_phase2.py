"""Phase 2 smoke and validation runs with separately counted baselines."""
import argparse
import json
from time import perf_counter
import numpy as np
import pandas as pd
from apexline.data_loader import ROOT
from apexline.baselines import load_processed_track, save_baselines
from apexline.fitness import Fitness
from apexline.optimisers import HillClimbing, SimulatedAnnealing, GeneticAlgorithm
from apexline.vehicle import VehicleModel

METHODS = {'hill_climbing': HillClimbing, 'annealing': SimulatedAnnealing, 'genetic': GeneticAlgorithm}


def run_optimiser(track, vehicle, method, budget, seed, mode='penalty', *, smoothness_weight=None):
    fitness = Fitness(track, vehicle, mode, smoothness_weight=smoothness_weight)
    optimiser = METHODS[method](fitness, track.n_control_points, budget, seed)
    start = perf_counter()
    genes, value = optimiser.optimise()
    runtime = perf_counter() - start
    verification = Fitness(track, vehicle, mode, smoothness_weight=smoothness_weight)
    verified_value = verification(genes)
    if value != verified_value:
        raise RuntimeError(f'{method} returned genes inconsistent with its objective.')
    result = verification.last_result
    row = {'method': method, 'seed': seed, 'budget': budget, 'mode': mode,
           'best_lap_time': result.lap_time if result.valid else None,
           'best_objective': value if np.isfinite(value) else None, 'valid': result.valid,
           'violation': result.violation if np.isfinite(result.violation) else None,
           'evaluations': fitness.evaluations,
           'runtime_s': runtime, 'verification_evaluations': verification.evaluations,
           'smoothness_weight': fitness.smoothness_weight, 'penalty_weight': fitness.penalty_weight}
    artifact = {'genes': None if genes is None else genes.tolist(), 'history': [(count, best if np.isfinite(best) else None) for count, best in optimiser.history],
                'config': optimiser.config, 'result': row}
    return row, artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--track', choices=['spielberg','monza'], default='spielberg')
    parser.add_argument('--budget', type=int, default=300)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--mode', choices=['penalty','reject','repair'], default='penalty')
    parser.add_argument('--methods', nargs='+', choices=list(METHODS), default=list(METHODS))
    args = parser.parse_args()
    if args.budget < 1:
        parser.error('budget must be positive for a demonstration.')
    vehicle = VehicleModel()
    track = load_processed_track(args.track, vehicle)
    baseline_results = save_baselines(args.track, track, vehicle)
    centre = baseline_results[0]['lap_time']
    print(f'{args.track} centreline={centre:.9f} s; shortest path={baseline_results[1]["lap_time"]:.9f} s', flush=True)
    output = ROOT / 'results' / 'phase2_validation'
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for method in args.methods:
        row, artifact = run_optimiser(track, vehicle, method, args.budget, args.seed, args.mode)
        row['track'] = args.track
        row['improvement_pct'] = 100 * (centre - row['best_lap_time']) / centre if row['valid'] else None
        run_name = f'{args.track}_{method}_{args.mode}_b{args.budget}_s{args.seed}'
        row['solution_file'] = f'{run_name}.json'
        artifact['result'] = row
        (output / f'{run_name}.json').write_text(json.dumps(artifact, indent=2, allow_nan=False), encoding='utf-8')
        rows.append(row)
        print(row, flush=True)
    summary = output / 'phase2_summary.csv'
    table = pd.DataFrame(rows)
    if summary.exists():
        table = pd.concat([pd.read_csv(summary), table], ignore_index=True)
        table = table.drop_duplicates(['track','method','seed','budget','mode'], keep='last')
    table.to_csv(summary, index=False)


if __name__ == '__main__':
    main()
