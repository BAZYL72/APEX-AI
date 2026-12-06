# Phase 3 validation

## Executed scope and regression

The initial Phase 0–2 regression suite passed **157 tests in 192.89 seconds** before implementation. The final suite passed **188 tests**, with no failures or errors, in 231.465 seconds. The final pytest transcript and JUnit XML are retained in `results/phase3_validation/`. Two operator-unit tests explicitly pin their reference constants so tuning the default YAMLs does not change the formulas under test. No simulator or optimizer implementation was changed for Phase 3.

Mandatory execution used 24 control points, 1000 evaluations per run, final seeds 0–19, and two Windows-spawn workers. All 280 mandatory combinations were executed and reconstructed. Optional control-point and Silverstone experiments were not run; Silverstone has no processed dataset. The 75 tuning runs and two benchmark runs are separate from the 280 final runs.

## Environment and traceability

```json
{
  "platform": "Windows-11-10.0.26300-SP0",
  "python": "3.14.7 (tags/v3.14.7:823f032, Aug  5 2026, 10:51:32) [MSC v.1944 64 bit (AMD64)]",
  "versions": {
    "PyYAML": "6.0.3",
    "numpy": "2.5.4",
    "pandas": "2.3.3",
    "scipy": "1.18.1"
  }
}
```

`requirements-lock.txt` records installed dependencies. Initial code/configuration and dataset hashes are retained in `results/phase3_validation/initial_state/`; frozen numerical sources and configuration copies are in `frozen_sources/`. Raw source provenance remains in `data/provenance.json` and `data/README.md`. The study uses the existing TUM Spielberg and Monza datasets, with unchanged processed inputs:

```json
{
  "monza": "80c874ae909644e5b7bfda24b67646de4b01b3416d01ea23367c6b5a9c5687cb",
  "spielberg": "b8badd046362d846ef90d1639deb16e0a73c90e82a2176947e8ea2054a3b50e4"
}
```

## Simulator settings and verified baselines

```yaml
downforce_k: 2.0e-05
drag_coeff: 0.0001
g: 9.81
kappa_max: 0.1
margin: 1.0
max_accel: 12.0
max_brake: 16.0
mu: 1.6
smoothness_weight: 692.8709285910452
v_max: 95.0

```

The objective is raw simulated time plus the frozen curvature-smoothness term. Penalty mode adds 1000.0 times the existing aggregate violation. The smoothness calibration remains the Phase 2 value. Baseline calculations and independent final verification do not consume optimizer budgets. Both centreline and local shortest-path saved genes were independently reconstructed during acceptance validation; shortest geometric length need not minimize lap time.

| track | baseline | lap_time | objective | verified |
| --- | --- | --- | --- | --- |
| spielberg | centreline | 82.5794 | 83.1988 | True |
| spielberg | shortest_path | 82.8393 | 83.5315 | True |
| monza | centreline | 97.3913 | 97.8883 | True |
| monza | shortest_path | 99.1297 | 99.6961 | True |

## Measured benchmark and budget decision

| track | runtime_s | evaluations | ms_per_evaluation | estimated_5000_s | estimated_full_suite_serial_s_at_5000 |
| --- | --- | --- | --- | --- | --- |
| monza | 7.41842 | 1000 | 7.41842 | 37.0921 | 18137.7 |
| spielberg | 14.4656 | 1000 | 14.4656 | 72.328 | 18137.7 |

Benchmark timings cover actual GA optimization, including candidate geometry, feasibility, physics, and operators. The projected 5,000-evaluation mandatory suite is about 5.04 hours serially (ideal two-worker projection 2.52 hours, without overhead). A common 1,000-evaluation budget was selected before tuning and final seeds: approximately 1.01 hours serially or 0.50 hours ideally on two workers for the mandatory suite, plus tuning and validation. These are estimates from GA timings; actual method/mode runtimes are in the measured tables. A 1,000-call budget supports a preliminary equal-budget comparison, not a claim of asymptotic convergence.

Actual final-batch UTC interval: 2026-11-15T05:39:18.315285+00:00 to 2026-11-15T06:04:56.190450+00:00. Per-run runtime excludes object construction, baseline evaluation, verification and file writes. Wall-clock timing depends on worker scheduling and system load.

## Development tuning and freeze

Exactly five configurations per method × five development seeds (100–104) × 1,000 evaluations = 75 runs and 75,000 search evaluations. Each candidate is an overlay on the initial Phase 2 settings retained in the initial snapshot. Selection ranks valid-run rate descending, then median valid raw lap time ascending, then variant name as a deterministic tie-break. Failed infrastructure runs must be resolved before selection; invalid solutions remain in the denominator.

```yaml
genetic:
  default: {}
  sigma_005: {mutation_sigma: 0.05}
  sigma_010: {mutation_sigma: 0.10}
  sigma_025: {mutation_sigma: 0.25}
  population_20: {population_size: 20}
hill_climbing:
  default: {}
  sigma_005: {neighbour_sigma: 0.05}
  sigma_015: {neighbour_sigma: 0.15}
  one_gene: {modified_genes: 1}
  restart_100: {stagnation_threshold: 100}
annealing:
  default: {}
  sigma_005: {neighbour_sigma: 0.05}
  sigma_015: {neighbour_sigma: 0.15}
  acceptance_060: {initial_acceptance: 0.6}
  final_ratio_001: {final_temperature_ratio: 0.01}
```

| method | variant | runs | valid_rate | median_lap_time | selected |
| --- | --- | --- | --- | --- | --- |
| annealing | acceptance_060 | 5 | 1 | 81.5719 | True |
| annealing | default | 5 | 1 | 81.6158 | False |
| annealing | final_ratio_001 | 5 | 1 | 81.6718 | False |
| annealing | sigma_005 | 5 | 1 | 81.7006 | False |
| annealing | sigma_015 | 5 | 0.8 | 81.6368 | False |
| genetic | default | 5 | 1 | 81.8908 | False |
| genetic | population_20 | 5 | 1 | 81.8118 | True |
| genetic | sigma_005 | 5 | 1 | 81.9939 | False |
| genetic | sigma_010 | 5 | 1 | 81.9578 | False |
| genetic | sigma_025 | 5 | 1 | 81.8374 | False |
| hill_climbing | default | 5 | 1 | 81.5696 | True |
| hill_climbing | one_gene | 5 | 1 | 81.6542 | False |
| hill_climbing | restart_100 | 5 | 1 | 81.5696 | False |
| hill_climbing | sigma_005 | 5 | 1 | 81.5866 | False |
| hill_climbing | sigma_015 | 5 | 0.8 | 81.5787 | False |

Frozen at **2026-11-15T05:38:23.974664+00:00**, before the final batch started. Snapshot SHA-256: `81f7e96f0f65a949858e81fe39dda4f0e4ecc59ab5ff041083e8b5ffebd8894f`. Final results were not used to retune parameters. Full frozen settings:

```yaml
annealing:
  calibration_samples: 50
  fallback_temperature: 1.0
  final_temperature_ratio: 0.001
  initial_acceptance: 0.6
  modified_genes: 3
  neighbour_sigma: 0.1
genetic:
  blend_alpha: 0.3
  crossover: blend
  crossover_rate: 0.9
  decreasing_mutation: true
  elitism: 2
  initial_sigma: 0.3
  minimum_mutation_sigma: 0.02
  mutation_rate: 0.1
  mutation_sigma: 0.15
  population_size: 20
  selection: tournament
  tournament_size: 3
hill_climbing:
  initial_sigma: 0.3
  modified_genes: 3
  neighbour_sigma: 0.1
  stagnation_threshold: 200

```

## Main comparison

| track | method | best_lap_time | mean_lap_time | median_lap_time | std_lap_time | valid_rate | median_runtime_s | improvement_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| monza | annealing | 97.026 | 97.0579 | 97.0505 | 0.022301 | 1 | 10.8419 | 0.349932 |
| monza | genetic | 97.0421 | 97.0629 | 97.0556 | 0.0168448 | 1 | 10.6367 | 0.344719 |
| monza | hill_climbing | 97.0117 | 97.0481 | 97.0472 | 0.0183389 | 1 | 10.5377 | 0.353343 |
| spielberg | annealing | 81.5042 | 81.6004 | 81.6035 | 0.044654 | 0.95 | 10.3578 | 1.18179 |
| spielberg | genetic | 81.7405 | 81.851 | 81.8488 | 0.0540085 | 1 | 12.1541 | 0.884769 |
| spielberg | hill_climbing | 81.4877 | 81.5704 | 81.5625 | 0.0400795 | 1 | 11.6615 | 1.23145 |

## Constraint handling

| variant | best_lap_time | median_lap_time | valid_rate | mean_objective | median_runtime_s | mean_violation | max_violation | min_evaluations | max_evaluations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| penalty | 81.7405 | 81.8488 | 1 | 82.4565 | 8.67844 | 0 | 0 | 1000 | 1000 |
| reject | 81.7405 | 81.8445 | 1 | 82.4525 | 8.48517 | 0 | 0 | 1000 | 1000 |
| repair | 81.7405 | 81.8501 | 1 | 82.458 | 8.80781 | 0 | 0 | 1000 | 1000 |

All modes use the same frozen GA parameters. Primary cross-mode comparisons use valid raw lap times and validity rates. Objective means are descriptive; infeasible-path treatment differs between modes, so objective scores are not treated as interchangeable cross-mode performance measures.

## GA operator study

| variant | best_lap_time | median_lap_time | std_lap_time | valid_rate | median_runtime_s |
| --- | --- | --- | --- | --- | --- |
| baseline | 81.7405 | 81.8488 | 0.0540085 | 1 | 9.70134 |
| fixed_mutation | 81.6479 | 81.7118 | 0.0361251 | 0.95 | 9.48102 |
| no_elitism | 81.7674 | 81.8824 | 0.0642828 | 1 | 9.96682 |
| roulette | 81.8407 | 81.9155 | 0.0672136 | 1 | 9.64452 |
| uniform | 81.7232 | 81.8154 | 0.0605465 | 1 | 9.02869 |

Baseline uses tournament selection, blend crossover, decreasing mutation, and two elites. Each nonbaseline changes exactly one factor: roulette selection, uniform crossover, fixed mutation, or zero elites. Frozen numerical parameters remain unchanged. Operator conclusions are based on distributions, not single best laps.

## Statistical comparisons

| track | method_a | method_b | n_a | n_b | p_value | median_difference_a_minus_b | alpha_bonferroni | significant | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| monza | genetic | hill_climbing | 20 | 20 | 0.0133205 | 0.00839965 | 0.0166667 | True | available |
| monza | genetic | annealing | 20 | 20 | 0.285305 | 0.00507758 | 0.0166667 | False | available |
| monza | hill_climbing | annealing | 20 | 20 | 0.239324 | -0.00332207 | 0.0166667 | False | available |
| spielberg | genetic | hill_climbing | 20 | 20 | 6.79562e-08 | 0.286284 | 0.0166667 | True | available |
| spielberg | genetic | annealing | 20 | 19 | 1.01236e-07 | 0.245282 | 0.0166667 | True | available |
| spielberg | hill_climbing | annealing | 20 | 19 | 0.0445396 | -0.041002 | 0.0166667 | False | available |

Times are valid raw lap times; invalid paths are excluded from time summaries/tests but retained in validity denominators. Standard deviation is the sample statistic (`ddof=1`). Mann–Whitney U is two-sided with SciPy method `auto`, separately for each track. The exact Bonferroni threshold is `0.05/3`, applied to three comparisons per track. Comparisons with fewer than five valid observations in either group are unavailable. Common seed labels identify algorithm random streams; these are not paired observations and the test is not a paired test. Median differences are seconds, method A minus B; statistical significance alone does not establish practical importance or identical-shaped distributions.

## Convergence

| track | method | variant | evaluations_to_90pct_own_gain | objective_at_25pct | objective_at_50pct | final_objective |
| --- | --- | --- | --- | --- | --- | --- |
| monza | annealing | baseline | 552 | 97.7181 | 97.6089 | 97.5459 |
| monza | genetic | baseline | 472 | 97.6493 | 97.5854 | 97.5535 |
| monza | hill_climbing | baseline | 312.5 | 97.6073 | 97.5562 | 97.5436 |
| spielberg | annealing | baseline | 609 | 82.8838 | 82.4232 | 82.223 |
| spielberg | genetic | baseline | 687.5 | 82.7989 | 82.6187 | 82.4586 |
| spielberg | hill_climbing | baseline | 449 | 82.4904 | 82.2559 | 82.1819 |

| track | method | variant | evaluations_to_90pct_own_gain | objective_at_25pct | objective_at_50pct | final_objective |
| --- | --- | --- | --- | --- | --- | --- |
| spielberg | genetic | penalty | 687.5 | 82.7989 | 82.6187 | 82.4586 |
| spielberg | genetic | reject | 685.5 | 82.8039 | 82.6147 | 82.451 |
| spielberg | genetic | repair | 690 | 82.7853 | 82.6093 | 82.458 |

| track | method | variant | evaluations_to_90pct_own_gain | objective_at_25pct | objective_at_50pct | final_objective |
| --- | --- | --- | --- | --- | --- | --- |
| spielberg | genetic | baseline | 687.5 | 82.7989 | 82.6187 | 82.4586 |
| spielberg | genetic | fixed_mutation | 735.5 | 82.7859 | 82.5565 | 82.3225 |
| spielberg | genetic | no_elitism | 703 | 82.8117 | 82.6411 | 82.4915 |
| spielberg | genetic | roulette | 680.5 | 82.8109 | 82.6665 | 82.5206 |
| spielberg | genetic | uniform | 678 | 82.7506 | 82.554 | 82.4156 |

Histories contain best-so-far objective after every fitness evaluation, including initialization, restarts, and SA calibration. Tables show median objective at 25%, 50%, and the end of the budget and median evaluations to 90% of each run's own achieved objective gain. Reaching a smaller personal gain sooner does not mean reaching a better absolute solution; compare milestone objectives and final raw-time distributions together. No claim of global optimality is made.

## Reproducibility, resume and artifact validation

Automated checks compare all three algorithms serially and with two spawned workers on the same small seeded matrix. Genes, objective, raw time, validity, counts and full histories match exactly; runtime is intentionally excluded. Fresh track/vehicle/fitness objects are checked. Real-track smoke integration covers all methods, modes, and five operator variants. Tests inject an interrupted run, corrupt a saved gene artifact, alter a CSV metric, change a budget, and verify recovery, retained valid records, distinct identities, and no duplicates. Explicit invalid-candidate tests check reject/penalty missing raw metrics and repair effective genes.

Acceptance reconstructs every mandatory and tuning solution from saved genes, checks expected combinations and configuration identities, checks NPZ checksums/metadata, exact search budgets, increasing history counts, nonincreasing objective histories, and agreement of final history values. Reconstruction uses `rtol=1e-10`, `atol=1e-9`; serial/parallel tests use exact equality. Source, processed-data, and numerical-package changes invalidate the frozen environment. Only the parent writes, with an output-directory lock and atomic files; run JSON is the final completion marker. Valid results survive resume unchanged. Prior unrelated CSV views are archived, and corrupt bundles are quarantined.

## Counts and failures

| experiment | completed | duplicates | failed | invalid_solutions | missing | required |
| --- | --- | --- | --- | --- | --- | --- |
| constraints | 60 | 0 | 0 | 0 | 0 | 60 |
| ga_operators | 100 | 0 | 0 | 1 | 0 | 100 |
| main_comparison | 120 | 0 | 0 | 1 | 0 | 120 |

Required: 280; completed: 280; failed: 0; missing: 0; duplicates: 0. Tuning: 75 reconstructed runs. Benchmark: two real-track runs. There were no failed or rerun mandatory combinations. Deliberate failure/corruption tests use isolated temporary directories, outside the study. Initial smoke records from an earlier infrastructure fingerprint remain preserved; the final smoke uses the final configuration.

## Artifacts and commands

- Raw CSVs: `results/raw/tuning.csv`, `main_comparison.csv`, `constraints.csv`, `ga_operators.csv`.
- Per-run artifacts: `results/raw/runs/`, `histories/`, `genes/`.
- Tables: `results/tables/tuning_summary.csv`, `main_summary.csv`, `significance.csv`, `constraints_summary.csv`, `ga_operators_summary.csv`, and three `*_convergence.csv` tables.
- Validation: `results/phase3_validation/benchmark.csv`, `frozen_config.json`, `initial_state/`, `frozen_sources/`, `acceptance.json`, `final_execution_status.json`, execution logs, `pytest.xml`, and `pytest.log`.
- Reproduction configuration: `configs/experiments.yaml`, `configs/tuning.yaml`, the three tuned algorithm YAMLs, and `requirements-lock.txt`.
- README contains executable commands for smoke, batches, resume, validation, statistics and pytest. No GUI, Git operations, uploads or Phase 5 plots were performed.

## Interpretation and limitations

HC has the lowest median valid lap time on both tracks: 81.562507 s on Spielberg and 97.047160 s on Monza. Its median improvements over the centrelines are 1.231446% and 0.353343%. HC also has the lowest sample standard deviation on Spielberg (0.040079 s); GA is most consistent by this metric on Monza (0.016845 s). HC has the lowest median objective at both intermediate milestones on both tracks and reaches 90% of its own achieved gain earliest. These observations support HC under this budget without establishing an unlimited-budget ranking.

After correction, Spielberg GA differs from HC and SA, while HC versus SA is not significant. On Monza only GA versus HC passes the corrected threshold; the median gap is just 0.008400 s. Reject has the lowest constraint-study median, but all three medians are within 0.005624 s and all 60 solutions are valid. Fixed mutation gives the lowest operator-study valid median (81.711844 s), with 95% validity; uniform crossover is the best median among the 100%-valid operator variants (81.815443 s). These operator/constraint comparisons are descriptive, without additional significance claims.

The two invalid final solutions are Spielberg SA seed 4 in the main comparison (violation 1.772819e-6) and Spielberg fixed-mutation GA seed 18 (violation 8.060347e-6). They are completed optimization runs, not execution failures. Their raw lap times and improvement percentages are missing, and their valid-run rates are 19/20. They were neither relabeled valid nor rerun to select a more favorable outcome. Final batch execution took approximately 25 minutes 38 seconds; regression tests overlapped the beginning of the main batch, so runtime comparisons also reflect shared machine load.

A full production resume subsequently reused all 280 final combinations with zero new or failed runs. All 1,065 retained run JSON/history/gene files (355 tuning and final runs times three artifacts) remained byte-identical; evidence is in `results/phase3_validation/resume_verification.json`. Exact benchmark numerical sources are retained in `benchmark_sources/` because an environment-consistency check was added to infrastructure after benchmarking and before tuning.

The findings apply to this fixed simplified planar simulator, two tracks, 24 controls, the tested hyperparameter neighborhood, and a 1,000-evaluation budget. Tuning on Spielberg may favor that track. The vehicle model omits combined tyre forces, elevation, banking, thermal effects and transient dynamics. Constraint checks and curvature depend on sampling. Runtime is machine/load dependent and multiprocessing adds overhead. The optional studies remain unexecuted. Main pairwise tests follow the requested correction; operator and constraint comparisons are descriptive. Independent benchmark measurements are not substituted for actual batch timings. Initial improvements can be meaningful while more evaluations could change the ranking.

**PHASE 3 COMPLETE — ALL ACCEPTANCE CHECKS PASSED**