"""Independent centreline and feasible geometric-length reference calculations."""
import argparse
import json
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from data_loader import ROOT
from constraints import handle_constraints
from fitness import Fitness
from track import Track
from vehicle import VehicleModel


def load_processed_track(name, vehicle=None, n_control_points=24):
    vehicle = vehicle or VehicleModel()
    if name not in ('spielberg', 'monza'):
        raise ValueError('Track must be spielberg or monza.')
    frame = pd.read_csv(ROOT / 'data' / 'processed' / f'{name}.csv')
    return Track(frame.x_m, frame.y_m, frame.w_tr_right_m, frame.w_tr_left_m,
                 n_control_points=n_control_points, margin_m=vehicle.margin, kappa_max=vehicle.kappa_max)


def evaluate_baseline(track, vehicle, genes, name, **metadata):
    fitness = Fitness(track, vehicle)
    objective = fitness(genes)
    result = fitness.last_result
    path = track.path_from_offsets(genes)
    return {'baseline': name, 'genes': np.asarray(genes).tolist(),
            'lap_time': result.lap_time, 'objective': objective if np.isfinite(objective) else None,
            'path_length': path.length, 'valid': result.valid,
            'violation': result.violation, 'smoothness_weight': fitness.smoothness_weight,
            'fitness_evaluations': fitness.evaluations, **metadata}


def centreline_baseline(track, vehicle):
    return evaluate_baseline(track, vehicle, np.zeros(track.n_control_points), 'centreline')


def refine_feasible_length(track, genes, max_sweeps=300, minimum_step=1e-4):
    """Poll both coordinate directions, reducing step only after a stationary sweep.

    Every accepted candidate passes the unchanged Track feasibility check.
    Convergence means no improving feasible coordinate move remains at the
    minimum tested step, with an absolute length improvement threshold of 1e-9 m.
    """
    current = np.array(genes, dtype=float, copy=True)
    initial = handle_constraints(track, current, 'reject')
    if initial.path is None or initial.violation != 0:
        raise ValueError('Coordinate refinement requires a feasible starting path.')
    length = initial.path.length
    calls = 1
    step = 0.1
    for sweep in range(1, max_sweeps + 1):
        improved = False
        for index in range(len(current)):
            for direction in (-1, 1):
                candidate = current.copy()
                candidate[index] = np.clip(candidate[index] + direction * step, -1, 1)
                if candidate[index] == current[index]:
                    continue
                result = handle_constraints(track, candidate, 'reject')
                calls += 1
                if result.path is not None and result.violation == 0 and result.path.length < length - 1e-9:
                    current, length = candidate, result.path.length
                    improved = True
        if not improved:
            if step <= minimum_step:
                return current, {'success': True, 'sweeps': sweep, 'geometry_calls': calls,
                                 'final_step': step, 'path_length': length,
                                 'message': 'No improving feasible coordinate move at the minimum step.'}
            step = max(minimum_step, step / 2)
    return current, {'success': False, 'sweeps': max_sweeps, 'geometry_calls': calls,
                     'final_step': step, 'path_length': length,
                     'message': 'Coordinate refinement reached its sweep limit.'}


def shortest_path_baseline(track, vehicle, maxiter=150):
    """L-BFGS-B length search with feasibility penalty and best-feasible retention.

    The penalty is 100000 metres per unit of the existing violation score.
    Every feasible geometry visited is eligible, even when line search terminates
    unsuccessfully. Final repaired endpoints are also checked. No lap times enter
    the length objective. Failed or infeasible solver endpoints receive a
    deterministic feasible coordinate refinement. This is a local baseline.
    """
    if not isinstance(maxiter, int) or isinstance(maxiter, bool) or maxiter < 1:
        raise ValueError('maxiter must be a positive integer.')
    best_genes = None
    best_length = float('inf')
    geometry_calls = 0

    def objective(genes):
        nonlocal best_genes, best_length, geometry_calls
        geometry_calls += 1
        result = handle_constraints(track, genes, 'penalty')
        if result.path is None or not np.isfinite(result.violation):
            return 1e20
        length = result.path.length
        if result.violation == 0 and length < best_length:
            best_genes, best_length = result.genes.copy(), length
        return length + 100000 * result.violation

    runs = []
    for offset in (0.0, 0.3, -0.3):
        initial = np.full(track.n_control_points, offset)
        objective(initial)
        solution = minimize(objective, initial, method='L-BFGS-B',
                            bounds=[(-1, 1)] * track.n_control_points,
                            options={'maxiter': maxiter, 'maxfun': 15000, 'ftol': 1e-10, 'maxls': 30})
        repaired = handle_constraints(track, solution.x, 'repair')
        if repaired.path is not None and repaired.violation == 0:
            objective(repaired.genes)
        fallback = None
        if not solution.success or repaired.violation != 0:
            if best_genes is None:
                raise ValueError('Geometric search found no feasible start for recovery.')
            refined, fallback = refine_feasible_length(track, best_genes)
            geometry_calls += fallback['geometry_calls']
            objective(refined)
        resolved = bool(solution.success and repaired.violation == 0) or bool(fallback and fallback['success'])
        runs.append({'start_offset': offset, 'success': bool(solution.success),
                     'message': str(solution.message), 'iterations': int(solution.nit),
                     'function_calls': int(solution.nfev), 'endpoint_repairs': repaired.repairs,
                     'resolved': resolved, 'fallback': fallback})
    if best_genes is None:
        raise ValueError('Geometric search found no feasible baseline.')
    return evaluate_baseline(track, vehicle, best_genes, 'shortest_path',
                             geometry_calls=geometry_calls, solver_runs=runs,
                             all_searches_resolved=all(run['resolved'] for run in runs),
                             status='Best feasible visited geometry; local length search')


def save_baselines(name, track, vehicle, output_dir=None):
    output = ROOT / 'results' / 'baselines' if output_dir is None else output_dir
    output.mkdir(parents=True, exist_ok=True)
    results = [centreline_baseline(track, vehicle), shortest_path_baseline(track, vehicle)]
    (output / f'{name}_baselines.json').write_text(json.dumps(results, indent=2, allow_nan=False), encoding='utf-8')
    pd.DataFrame([{key: value for key, value in result.items() if key not in ('genes', 'solver_runs')} for result in results]).to_csv(output / f'{name}_baselines.csv', index=False)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tracks', nargs='+', choices=['spielberg', 'monza'], default=['spielberg', 'monza'])
    args = parser.parse_args()
    vehicle = VehicleModel()
    for name in args.tracks:
        results = save_baselines(name, load_processed_track(name, vehicle), vehicle)
        for result in results:
            print(name, result['baseline'], result['lap_time'], result['path_length'], result['valid'], flush=True)


if __name__ == '__main__':
    main()
