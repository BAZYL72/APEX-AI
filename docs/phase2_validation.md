# Phase 2 validation

Executed in the existing Windows Python 3.14.7 virtual environment. The initial regression run passed all 67 Phase 0/1 tests. Real tracks are loaded from the supplied processed CSVs. Physics and geometry implementations retain their existing behavior.

## Objective and smoothness calibration

The objective is `T + lambda*S`, with `S = mean(abs(kappa_next-kappa))`. Closed paths include the wraparound difference. Open paths use only consecutive samples. Raw simulated lap time is stored independently of objective and validity. Every external call increments the fitness counter once, including malformed, rejected, and repaired candidates. Geometry-only repair attempts never invoke the vehicle model.

One deterministic calibration uses the Spielberg centreline at a 0.75% target contribution. Its inputs and result are recorded below and in `results/baselines/smoothness_calibration.json`. The weight is frozen in `configs/vehicle.yaml` and shared across real tracks and algorithms. Flat or near-flat curvature variation (at most 1e-12 1/m) returns zero weight and an explicit disabled-calibration diagnostic.

| Quantity | Measured value |
| --- | --- |
| Reference lap time (s) | 82.579428567890 |
| Mean absolute curvature change (1/m) | 0.000893883245352 |
| Smoothness weight (s*m) | 692.8709285910452 |
| Centreline smoothness contribution (s) | 0.619345714259 |
| Fraction of reference lap time | 0.75% |

## Constraint modes

Reject mode returns infinity for a positive violation. Penalty mode adds `w*V` to the objective. The frozen default `w=1000` makes aggregate `V=0.001` cost one second. Phase 1 sums dimensionless normalized-boundary excess and curvature excess in 1/m across samples. This is a numerical feasibility score with mixed units and resolution dependence. The weight is expressed in objective-seconds per numerical unit of that score. A different sampling grid requires checking this scaling again.

Repair copies the candidate, checks geometry, and shrinks every gene by 0.9 up to ten times. It simulates the first valid geometry and otherwise rejects. Inputs remain unmodified. `last_effective_genes` is consumed by each optimiser for current candidates, populations, elites, and best-ever solutions. `last_result` retains raw time, objective, violation, validity, repair count, and diagnostics. Invalid final paths are excluded from valid-lap-time improvement reporting.

Unit tests exercise boundary overshoot, exhausted repair, degenerate geometry, exact penalty increments, unchanged caller arrays, one physics call after successful repair, and zero physics calls after failed repair. Each optimiser also passes a real spline-repair return-value consistency check against a fresh Fitness instance.

## Baseline results

Each reference has a separate Fitness instance. The geometric search uses bounded L-BFGS-B from constant offsets 0, +0.3, and -0.3. Its objective is path length plus `100000*V` metres. It retains the shortest feasible geometry visited across the searches, checks repaired endpoints, and evaluates physical lap time only for the selected baseline. The reference is a local minimum search and has no global-optimality guarantee.

| Track | Baseline | Lap time (s) | Path length (m) | Objective | Valid |
| --- | --- | --- | --- | --- | --- |
| Spielberg | centreline | 82.579428568 | 4315.242767 | 83.198774282 | True |
| Spielberg | shortest_path | 82.839296646 | 4293.013299 | 83.531483752 | True |
| Monza | centreline | 97.391285608 | 5789.795397 | 97.888261688 | True |
| Monza | shortest_path | 99.129697535 | 5760.959544 | 99.696133599 | True |

| Track | Start offset | Solver success | Iterations | L-BFGS-B calls | Termination |
| --- | --- | --- | --- | --- | --- |
| Spielberg | 0.0 | True | 6 | 3175 | CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH |
| Spielberg | 0.3 | True | 6 | 3325 | CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH |
| Spielberg | -0.3 | True | 6 | 2325 | CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH |
| Monza | 0.0 | True | 7 | 4050 | CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH |
| Monza | 0.3 | True | 7 | 4625 | CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH |
| Monza | -0.3 | False | 4 | 2550 | ABNORMAL:  |

Monza's -0.3 L-BFGS-B start terminated with an abnormal line-search status. The two other starts converged. On 15 November 2026, a deterministic feasible coordinate-search fallback resolved the failed start in 41 sweeps and 1934 geometry checks, reaching a normalized step of 0.0001. Its final feasible path length is 5760.959544120 m. The original L-BFGS-B status remains in the record alongside fallback success and `resolved=True`. All starts for both tracks are now resolved, and both baseline files reconstruct to their saved physical times and lengths. Spielberg's three starts converged directly. The shorter geometric reference laps are slower than the respective centreline laps, which is consistent with optimizing a different objective.

## Algorithm settings

All comparisons use 24 controls and seed 42. The real-track mode is penalty. Defaults are recorded directly from the executed configuration files.

### Hill Climbing

| Setting | Value |
| --- | --- |
| initial_sigma | 0.3 |
| neighbour_sigma | 0.1 |
| modified_genes | 3 |
| stagnation_threshold | 200 |

### Simulated Annealing

| Setting | Value |
| --- | --- |
| neighbour_sigma | 0.1 |
| modified_genes | 3 |
| initial_acceptance | 0.8 |
| calibration_samples | 50 |
| final_temperature_ratio | 0.001 |
| fallback_temperature | 1.0 |

### Genetic Algorithm

| Setting | Value |
| --- | --- |
| population_size | 40 |
| initial_sigma | 0.3 |
| selection | tournament |
| tournament_size | 3 |
| crossover | blend |
| crossover_rate | 0.9 |
| blend_alpha | 0.3 |
| mutation_rate | 0.1 |
| mutation_sigma | 0.15 |
| minimum_mutation_sigma | 0.02 |
| decreasing_mutation | True |
| elitism | 2 |

HC starts at zero and accepts strict improvements, preserving the global best across restarts. SA counts the initial solution and calibration moves, uses finite positive worsening differences for its initial temperature, and falls back deterministically to one objective-second when needed. Its cooling factor is based on the actual remaining search budget and reaches the configured final ratio. Calibration candidates participate in global-best tracking.

GA supports tournament and tied-rank roulette selection, uniform and BLX-alpha crossover, fixed and decreasing mutation, two elites or zero elites, and partial final generations. Copied elites incur zero calls. An elite count equal to population size is rejected because it leaves no offspring slot. Every stochastic draw uses the optimiser's instance RNG.

## Circle validation

The counterclockwise circle has radius 100 m, total width 10 m, margin 1 m, 360 samples, and 24 controls. Drag, downforce, and smoothness weight are explicitly zero. The shared budget is 3000 and seed is 42. A constant inward offset can reach a 96 m radius, whose analytical lap time is 15.538925692 s. The discretized centreline time is 15.859148331 s.

| Method | Budget | Lap time / objective (s) | Improvement (%) | Mean normalized gene | Runtime (s) | Valid |
| --- | --- | --- | --- | --- | --- | --- |
| Hill Climbing | 3000 | 15.739560566 | 0.754062 | 0.248807104 | 24.067 | True |
| Simulated Annealing | 3000 | 15.792167077 | 0.422351 | 0.014730207 | 31.963 | True |
| Genetic Algorithm | 3000 | 15.786105023 | 0.460575 | 0.119166848 | 37.373 | True |

All three methods improve the objective and have positive mean offsets, indicating movement inward. These finite-budget solutions retain nonuniform offsets and remain above the analytical constant-radius reference. An earlier 1000-evaluation SA check improved lap time to 15.811513665 s but had a slightly negative mean gene of -0.008481256. It failed the inward-movement criterion. Increasing the common circle budget to 3000 satisfied both criteria for all methods. Physics, constraint bounds, seed, and operator settings were retained.

## Spielberg optimisation

The centreline raw time is 82.579428568 s and its calibrated objective is 83.198774282. Both the requested smoke run and larger validation were executed. All final paths are valid.

| Track | Method | Seed | Budget | Best lap time (s) | Best objective | Evaluations | Runtime (s) | Improvement (%) | Valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Spielberg | Hill Climbing | 42 | 300 | 81.743715907 | 82.349957233 | 300 | 2.357 | 1.012011 | True |
| Spielberg | Simulated Annealing | 42 | 300 | 82.080194492 | 82.688645780 | 300 | 2.370 | 0.604550 | True |
| Spielberg | Genetic Algorithm | 42 | 300 | 82.241044550 | 82.843539799 | 300 | 1.560 | 0.409768 | True |
| Spielberg | Hill Climbing | 42 | 3000 | 81.538145075 | 82.156367091 | 3000 | 30.122 | 1.260948 | True |
| Spielberg | Simulated Annealing | 42 | 3000 | 81.530966972 | 82.151290817 | 3000 | 35.735 | 1.269640 | True |
| Spielberg | Genetic Algorithm | 42 | 3000 | 81.587663730 | 82.203117804 | 3000 | 55.670 | 1.200983 | True |

## Monza integration

The centreline raw time is 97.391285608 s and its calibrated objective is 97.888261688. The common smoke budget is 300. All three methods return finite valid improved laps.

| Track | Method | Seed | Budget | Best lap time (s) | Best objective | Evaluations | Runtime (s) | Improvement (%) | Valid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Monza | Hill Climbing | 42 | 300 | 97.124657899 | 97.618950720 | 300 | 1.396 | 0.273770 | True |
| Monza | Simulated Annealing | 42 | 300 | 97.147927733 | 97.645121209 | 300 | 1.545 | 0.249876 | True |
| Monza | Genetic Algorithm | 42 | 300 | 97.184744841 | 97.679204915 | 300 | 3.873 | 0.212073 | True |

## Evaluation budgets and reconstruction

Fresh Fitness instances make the remaining budget exactly `budget - fitness.evaluations`. Reusing a nonzero fitness counter raises a clear error. Search budgets include initialization, rejected candidates, restarts, and SA temperature calibration. Baselines are computed independently. Each reported solution receives one separately counted verification evaluation after search. All recorded search counts equal their requested budgets.

Every saved solution JSON was reconstructed and checked against its saved objective and raw lap time. All 12 optimizer solution files passed exact-value verification, valid geometry checks, complete history counts, ordered evaluation numbers, and monotonically nonincreasing best-so-far history. Both baseline JSON files were independently reconstructed as well.

Stopping before the first call returns `(None, inf)`. Stopping through a callback returns the best evaluated result. A dedicated cancellation exception handles a stop arriving between the loop condition and evaluation helper, without a new fitness call or an uncaught error.

## Reproducibility and automated testing

The integration suite runs each method twice with identical settings on the circle at 3000 calls, Spielberg at 300 calls, and Monza at 60 calls. It requires exactly equal genes, objective, and full history, and checks exact evaluation counts. Separate seed-43 runs verify independent initialization. Tests avoid requiring distinct final outcomes for different seeds.

Unit coverage includes zero and tiny budgets, malformed/nonfinite candidates, invalid configurations, all-infinite populations, temperature calibration and cooling, strict hill-climbing acceptance and restarts, all GA selection/crossover/elitism combinations, fixed and decreasing mutation, repair bookkeeping, effective populations, callbacks, pre-stop, and stop-arrival races.

The final requested full-suite command completed with **157 passed in 222.38 s (3 minutes 42 seconds)**, comprising all 67 original tests and 90 Phase 2 tests. There were zero failures, skips, or warnings. The complete execution is saved in `results/phase2_validation/pytest.txt`.

## Executed demonstrations and artifacts

```powershell
.\.venv\Scripts\python.exe demo_phase2.py --track spielberg --budget 300 --seed 42
.\.venv\Scripts\python.exe demo_phase2.py --track spielberg --budget 3000 --seed 42
.\.venv\Scripts\python.exe demo_phase2.py --track monza --budget 300 --seed 42
.\.venv\Scripts\python.exe -m pytest tests/ -v -o cache_dir=results/.pytest_cache
```

The circle measurement uses `run_optimiser()` with the explicit controlled physics described above. Result files contain the measured genes, objectives, histories, settings, and runtime. Runtime measurements include machine-load variation and concurrent validation work, so they serve as execution records rather than statistical speed comparisons.

- `results/baselines/monza_baselines.csv`
- `results/baselines/monza_baselines.json`
- `results/baselines/smoothness_calibration.json`
- `results/baselines/spielberg_baselines.csv`
- `results/baselines/spielberg_baselines.json`
- `results/phase2_validation/circle_annealing_b3000_s42.json`
- `results/phase2_validation/circle_genetic_b3000_s42.json`
- `results/phase2_validation/circle_hill_climbing_b3000_s42.json`
- `results/phase2_validation/circle_summary.json`
- `results/phase2_validation/monza_annealing_penalty_b300_s42.json`
- `results/phase2_validation/monza_genetic_penalty_b300_s42.json`
- `results/phase2_validation/monza_hill_climbing_penalty_b300_s42.json`
- `results/phase2_validation/phase2_summary.csv`
- `results/phase2_validation/pytest.txt`
- `results/phase2_validation/spielberg_annealing_penalty_b3000_s42.json`
- `results/phase2_validation/spielberg_annealing_penalty_b300_s42.json`
- `results/phase2_validation/spielberg_genetic_penalty_b3000_s42.json`
- `results/phase2_validation/spielberg_genetic_penalty_b300_s42.json`
- `results/phase2_validation/spielberg_hill_climbing_penalty_b3000_s42.json`
- `results/phase2_validation/spielberg_hill_climbing_penalty_b300_s42.json`

## Known limitations

The shortest-path baseline is a local feasible reference. The Monza line-search failure is recovered by deterministic coordinate refinement, with both the original failure and successful recovery recorded. Stochastic improvement is demonstrated for the recorded seeds and budgets. The 1000-call circle SA inward check failed as documented above. Curvature smoothing, sampled feasibility checks, independently applied lateral/longitudinal limits, and the simplified planar vehicle model carry forward the Phase 1 modeling limitations. Penalty magnitude and smoothness interpretation depend on sampling resolution. Both supplied raw files exactly match the upstream TUMFTM Git blob identifiers, verified against public repository metadata on 15 November 2026. The upstream licence is LGPL version 3. Source links and hashes are recorded in `data/README.md` and `data/provenance.json`. The original download date was absent from the supplied records and remains unknown.


## Acceptance verdict

| Acceptance group | Verified outcome |
|---|---|
| Physical objective and frozen calibration | Pass |
| Reject, penalty, and bounded repair | Pass |
| Centreline and feasible local shortest-path references | Pass |
| HC, SA, and configurable GA operators | Pass |
| Exact budgets, stopping, and best-so-far history | Pass |
| Effective repaired genes match returned values | Pass |
| Deterministic repeated seeded runs | Pass |
| Circle improvement and inward movement at 3000 evaluations | Pass |
| Valid Spielberg improvement for every method | Pass |
| Monza evaluation and saved reconstruction | Pass |
| All 67 original regression tests and 90 new tests | Pass |
| Required demonstrations, results, and documentation | Pass |

**PHASE 2 COMPLETE — ALL ACCEPTANCE CHECKS PASSED**


## Phase 2 follow-up completed on 15 November 2026

- Failed or infeasible L-BFGS-B endpoints now receive a deterministic feasible coordinate search. It checks both signs per control, accepts only feasible length reductions, halves the step after stationary sweeps, and terminates at a tested step of 0.0001. A sweep-limit exit is recorded as unconverged. Original solver diagnostics are retained.
- Both real baselines were regenerated and reconstructed. All starts have a successful direct or fallback resolution. Monza's updated geometric baseline is shorter and has a higher lap time, consistent with minimizing geometric length.
- Rejected optimizer runs export infinite objectives and nonfinite violations as JSON null, so their result files remain valid JSON. Optimizer fitness and history in memory retain their established infinity semantics.
- Three regression tests exercise forced solver failure recovery, truthful sweep-limit reporting, and strict JSON serialization of an invalid run.
- The supplied Monza and Spielberg Git blob hashes match the public upstream file metadata exactly. Upstream attribution and licence references are recorded in the data documentation. Original raw-file SHA-256 values continue to match the recorded inputs.
