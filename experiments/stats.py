"""Summaries and independent-sample Mann-Whitney comparisons of verified runs."""
import argparse
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
from apexline.data_loader import ROOT
from experiments.experiment_runner import ExperimentRunner, atomic_bytes

ALPHA = 0.05 / 3


def summarize(frame, group_columns):
    rows = []
    for keys, group in frame.groupby(group_columns, dropna=False, sort=True):
        keys = keys if isinstance(keys, tuple) else (keys,)
        valid = group[group.valid]
        times = valid.best_lap_time.dropna()
        baseline = float(group.centreline_time.iloc[0])
        median = times.median()
        row = dict(zip(group_columns, keys))
        row.update(runs=len(group), valid_runs=len(times), valid_rate=len(times) / len(group),
                   best_lap_time=times.min(), mean_lap_time=times.mean(), median_lap_time=median,
                   std_lap_time=times.std(ddof=1), median_runtime_s=group.runtime_s.median(),
                   mean_objective=group.best_value.mean(), mean_violation=group.violation.mean(),
                   max_violation=group.violation.max(), min_evaluations=group.evaluations.min(),
                   max_evaluations=group.evaluations.max(), centreline_time=baseline,
                   improvement_pct=100 * (baseline - median) / baseline)
        rows.append(row)
    return pd.DataFrame(rows)


def significance(frame):
    rows = []
    for track in sorted(frame.track.unique()):
        group = frame[frame.track == track]
        for first, second in combinations(['genetic','hill_climbing','annealing'], 2):
            a = group[(group.method == first) & group.valid].best_lap_time.dropna().to_numpy()
            b = group[(group.method == second) & group.valid].best_lap_time.dropna().to_numpy()
            row = {'track':track, 'method_a':first, 'method_b':second, 'n_a':len(a), 'n_b':len(b),
                   'alpha_bonferroni':ALPHA, 'median_difference_a_minus_b':np.nan,
                   'u_statistic':np.nan, 'p_value':np.nan, 'significant':None, 'status':'unavailable'}
            # Fewer than five valid runs is too sparse for the planned distribution comparison.
            if min(len(a), len(b)) >= 5:
                test = mannwhitneyu(a, b, alternative='two-sided', method='auto')
                row.update(u_statistic=float(test.statistic), p_value=float(test.pvalue),
                           significant=bool(test.pvalue < ALPHA),
                           median_difference_a_minus_b=float(np.median(a)-np.median(b)), status='available')
            else:
                row['reason'] = 'Fewer than five valid observations in at least one group.'
            rows.append(row)
    return pd.DataFrame(rows)


def convergence_summary(runner, specs):
    rows = []
    for spec in specs:
        row = runner.read_completed(spec)
        _, history_path, _ = runner.paths(spec)
        with np.load(history_path, allow_pickle=False) as stored:
            values = stored['best_so_far']
        start, end = values[0], values[-1]
        target = start - 0.9 * (start-end)
        reached = np.flatnonzero(values <= target) if np.isfinite(target) else np.array([])
        rows.append({'track':spec['track'], 'method':spec['method'], 'variant':spec['variant'],
                     'seed':spec['seed'], 'evaluations_to_90pct_own_gain':int(reached[0]+1) if reached.size else None,
                     'objective_at_25pct':values[max(0,int(len(values)*0.25)-1)],
                     'objective_at_50pct':values[max(0,int(len(values)*0.5)-1)], 'final_objective':end})
    return pd.DataFrame(rows).groupby(['track','method','variant']).median(numeric_only=True).drop(columns='seed').reset_index()


def analyze(runner, output=None, full=True):
    output = ROOT / 'results/tables' if output is None else output
    frames = {name: runner.validate_experiment(name, full=full) for name in ('main_comparison','constraints','ga_operators')}
    tables = {'main_summary':summarize(frames['main_comparison'], ['track','method']),
              'significance':significance(frames['main_comparison']),
              'constraints_summary':summarize(frames['constraints'], ['track','variant']),
              'ga_operators_summary':summarize(frames['ga_operators'], ['track','variant'])}
    for name in frames:
        tables[f'{name}_convergence'] = convergence_summary(runner, runner.combinations(name))
    for name, table in tables.items():
        atomic_bytes(output / f'{name}.csv', table.to_csv(index=False).encode())
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT / 'configs/experiments.yaml'))
    args = parser.parse_args()
    for name, frame in analyze(ExperimentRunner(args.config)).items():
        print(name)
        print(frame.to_string(index=False))


if __name__ == '__main__':
    main()
