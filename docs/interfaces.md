# Interface contract

The Phase 0 public methods and six-field `Path` construction remain compatible. Phase 1 extends the geometry conventions for signed curvature and genuine open paths as required by the implementation specification.

## Coordinates and genes

- A gene vector is a finite NumPy 1D float array of shape `(n_control_points,)`, default 24.
- Genes lie in `[-1, 1]`. Minus one selects the right usable boundary, zero the centreline, and plus one the left usable boundary relative to travel.
- Positive normalized offsets multiply `w_tr_left_m - margin_m`, and negative offsets multiply `w_tr_right_m - margin_m`. Both half-widths must exceed the margin.
- Distances use metres, speeds m/s, times seconds, and curvature 1/m.
- Closed control points have equal centreline arc-length spacing over `[0, length)`. Open control points include both endpoints. The cubic spline appends the first gene at the closing knot for periodic tracks and uses natural boundary conditions for open tracks.

## Public methods

| Item | Input | Return |
|---|---|---|
| `Track.path_from_offsets(genes)` | `(n_control_points,)` genes | `Path` |
| `Track.violations(path)` | `Path` | Nonnegative float, zero for valid |
| `VehicleModel.speed_profile(path)` | `Path` | `(N,)` speeds in m/s |
| `VehicleModel.lap_time(path)` | `Path` | Python float seconds |
| `Fitness.__call__(genes)` | Genes | Float to minimise, with evaluation accounting |
| `Optimiser.optimise()` | None | `(best_genes, best_value)` |

`Track` retains its existing positional constructor arguments and adds optional `closed=True`. Its defaults remain 24 controls, `margin_m=1.0`, and `kappa_max=0.1`. `Track.circle()` retains the Phase 0 defaults and signature. `VehicleModel` constructor and configuration overlay behavior are documented in the README.

## Path representation

`Path(x, y, ds, s, kappa, u, closed=True)` contains sampled X/Y coordinates, segment distances, cumulative path distance, signed curvature, and interpolated normalized offsets. All sample arrays have shape `(N,)`. A closed path's `ds` has shape `(N,)` and includes the final-to-first segment. An open path's `ds` has shape `(N-1,)` and contains forward segments only. `s[0]` is zero. `length` is the sum of `ds`. Closed paths omit a duplicate final point.

Phase 1 uses signed curvature to preserve turning direction. The existing surrogate already takes its absolute magnitude, and the vehicle corner-speed calculation does so as well. The open-path segment-count extension is necessary to represent a straight without a spurious closing segment. Both conventions are covered by the existing Phase 0 tests and new Phase 1 tests.

Curvature uses first and second derivatives with respect to path arc length and a three-sample moving average. Closed tracks use periodic differences and filtering. Open tracks use one-sided endpoint derivatives and edge-padded filtering.

`Track.violations` sums sampled `max(abs(u)-1, 0)` and sampled `max(abs(kappa)-kappa_max, 0)`. The first term is dimensionless and the second is in 1/m. Their unweighted sum is a feasibility score with mixed units. It increases with sample count and is reserved for feasibility checks. Nonfinite, inconsistent-distance, or degenerate paths yield infinity. Invalid genes and degenerate path construction raise `ValueError`. Spline overshoots are retained for detection.

## Optimiser and result contracts

`Optimiser(fitness, n, budget, seed, progress_callback=None, stop_event=None)` uses `np.random.default_rng(seed)`. Every fitness evaluation counts, including rejected candidates. History contains `(evaluations, best_so_far)`. Phase 2 requires a fresh fitness with zero evaluations, making `budget_left()` exactly `budget - fitness.evaluations`. Reusing a nonzero counter raises `ValueError` to prevent ambiguous comparison budgets.

The planned results CSV retains this schema.

```text
track,method,variant,seed,best_lap_time,best_value,evaluations,runtime_s,valid
```

`best_lap_time` records raw physical simulation time. `valid` is boolean. The current `StubFitness` remains a path-length and absolute-curvature surrogate.

## Responsibility map

- Umer owns repository coordination, README, and data loading.
- Bazyl owns track geometry, vehicle physics, and validation.
- Usayd owns the optimiser base, surrogate fitness, and Phase 2 search algorithms.


## Phase 2 evaluation details

`Fitness(track, vehicle, mode="penalty", *, smoothness_weight=None, penalty_weight=None)` returns a Python float and increments `evaluations` exactly once for every call, including rejected candidates. The default smoothness weight comes from the vehicle configuration and the default penalty weight from `configs/fitness.yaml`. Calibration is explicit and performed independently of search.

`last_effective_genes` is a copied array containing the candidate after any repair, or None for malformed input. `last_result` exposes objective, lap_time, smoothness, violation, valid, repairs, and diagnostic. A finite penalized objective can belong to an invalid path. Consumers must inspect validity before treating the simulated time as a valid lap.

`Optimiser.evaluate()` returns the objective and exposes its own `last_effective_genes`. Search methods use that array for current solutions, populations, elites, and best-ever tracking. Nonfinite candidate arrays raise before evaluation in the optimiser helper. Direct malformed calls to Fitness return infinity and count once. A zero-budget or pre-stopped run returns `(None, inf)`. All-infinite runs retain the first evaluated candidate with an infinite objective.

`HillClimbing`, `SimulatedAnnealing`, and `GeneticAlgorithm` preserve the base constructor's positional parameters and add keyword-only `config=None`. A dictionary or YAML path overlays the corresponding checked configuration. Every random operation uses the instance generator. Baseline calculations and result verification use separate fitness instances.
