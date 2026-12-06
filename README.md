# ApexLine Lab

Racing-line optimisation at Monza and Spielberg.

AL-2002 Artificial Intelligence Lab, Fall 2026  
Team — Bazyl Sheikh, Usayd Arsalan, Umer Hafeez

## Repository layout

| Path | Contents |
| --- | --- |
| [APEX_AI.pdf](APEX_AI.pdf) | Academic report, including the methodology and results |
| `main.py` | Desktop application launcher |
| `apexline/` | Track preparation, geometry, vehicle physics, fitness, baselines, optimisers and GUI |
| `experiments/` | Study configuration and execution, demonstrations, benchmarking, tuning, validation and statistics |
| `configs/` and `data/` | Numerical settings, experiment matrices, circuit inputs and data provenance |
| `results/` | Generated runs, tables, GUI sessions and diagnostic figures |
| `docs/` | Historical validation records, editable report source and [Overleaf archive](docs/overleaf/ApexLine-Lab-Overleaf.zip) |
| `tests/` | Unit, integration, reproducibility and desktop regression tests |

Run the commands below from the repository root using the project environment. The Python packages load directly from the checkout. Report figures stay under `docs/overleaf/figures/` so Overleaf can resolve them. To regenerate those figures from the repository root, run `python docs/overleaf/make_figures.py .`.

## Phase 1

The local data pipeline resamples Monza and Spielberg, constructs racing lines from normalized sideways control points, and evaluates them with a deterministic point-mass vehicle model. Phase 2 adds physical fitness, feasibility handling, baselines, and three seeded optimisers. Phase 3 adds reproducible experiments and statistical comparisons. Phase 4 adds the interactive desktop application described below.

## Installation and execution

Use Python 3.14 to reproduce the tested environment. Install the pinned runtime and test dependencies from `requirements-lock.txt`. An existing `.venv` is available in this workspace. Activate it in PowerShell and run the entry points.

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m apexline.prepare_tracks
python main.py
python -m pytest tests/ -v
```

On a fresh checkout, create an environment with `python -m venv .venv` first. Linux/macOS activation uses `source .venv/bin/activate`. If PowerShell activation is unavailable, invoke `.\.venv\Scripts\python.exe` directly. The system Python on the validation machine lacks PyYAML, while the existing virtual environment contains the required packages.

The default pytest cache directory in this workspace has an access restriction. A writable cache override runs the same suite without cache warnings.

```powershell
python -m pytest tests/ -v -o cache_dir=results/.pytest_cache
python -m apexline.prepare_tracks --tracks spielberg monza --spacing 5
python -m experiments.demo_phase2 --track spielberg --budget 300 --seed 42
```

## Data and artifacts

The existing source files are `data/raw/Monza.csv` and `data/raw/Spielberg.csv`. The local loader resolves track names case-insensitively and supports comma or semicolon delimiters, comments, and commented headers. Raw inputs are treated as immutable. Provenance details are recorded to the extent available in `data/README.md`.

Preparation produces `data/processed/monza.csv` and `data/processed/spielberg.csv`, plus track boundary figures under `results/figures/`. The `results/` directory is runtime output and starts empty; experiments, GUI sessions, logs, and plots are recreated when their respective workflows run. The phase-wise Markdown reports in `docs/` are historical validation records and do not represent currently loaded GUI results. Scripts resolve data and output paths from their own project root.

## Public API

```python
import numpy as np
from apexline.data_loader import get_track
from apexline.preprocess import preprocess_track
from apexline.track import Track
from apexline.vehicle import VehicleModel

vehicle = VehicleModel()
df = preprocess_track(get_track('spielberg'))
track = Track(df.x_m, df.y_m, df.w_tr_right_m, df.w_tr_left_m,
              margin_m=vehicle.margin, kappa_max=vehicle.kappa_max)
path = track.path_from_offsets(np.zeros(24))
violations = track.violations(path)
speeds = vehicle.speed_profile(path)
lap_time = vehicle.lap_time(path)
```

`VehicleModel(config=None, *, initial_speed=None, tolerance=1e-10, max_iterations=10000)` accepts a dictionary or YAML path overlaying the default configuration. Unknown parameters and invalid numeric values raise `ValueError`. `initial_speed=None` uses the locally permitted flying-start speed for open paths. Use `initial_speed=0` for rest or another finite speed in `[0, v_max]`. Infeasible requested starts raise `ValueError`. Closed tracks solve their cyclic speed profile independently of this open-track setting.

Synthetic generators in `apexline/test_tracks.py` return the same `Track` interface. The circle is counterclockwise. The straight is open and points along positive X.

## Model and numerical conventions

- Lengths are metres, speeds m/s, times seconds, and signed curvature 1/m. Parameter units are annotated in `configs/vehicle.yaml`.
- Twenty-four normalized controls are uniformly spaced in centreline arc length. Positive genes move left, negative genes right. Cubic interpolation is periodic on closed tracks and natural on open tracks. Overshoots remain visible and contribute to constraint violations.
- `s_m` records sampling distance on the raw closed polyline. Path `s` and `ds` are recomputed from actual path coordinates. Resampling uses linear interpolation and three-point periodic width smoothing. The real-track length-preservation test allows 0.1% relative error.
- Curvature uses nonuniform arc-length finite differences followed by a three-sample average. Closed derivatives and filtering wrap around the loop. Open derivatives use one-sided endpoints and edge-padded filtering.
- Grip grows with squared speed according to the configured simplified downforce formula. Propulsion loses acceleration to quadratic drag. Braking includes quadratic drag evaluated at downstream speed.
- The speed solver repeatedly enforces every forward acceleration and backward braking constraint until squared-speed changes are at most `1e-10 (m/s)^2`. It verifies the final constraints and raises on iteration exhaustion. Lap time uses segment endpoint average speeds, including the closing segment.
- Existing numeric vehicle settings were retained, including braking at 16 m/s², drag coefficient 0.0001 1/m, and downforce coefficient 0.00002 s²/m². Margin is 1 m and Phase 2 freezes the smoothness weight at 692.8709285910452 s*m from a Spielberg centreline calibration.

## Limitations and validation

This simplified planar model treats lateral and longitudinal limits independently. Elevation, banking, combined tyre forces, power/gears, thermal effects, and transient vehicle dynamics are omitted. Curvature filtering and spatial resolution affect tight-corner speed estimates. Constraint checks apply at sampled path points. Offset boundaries can form local geometric artifacts on very tight bends. Vehicle parameters require calibration before comparisons with measured racing performance.

The measured centreline results are 82.579429 s for Spielberg and 97.391286 s for Monza. These are baseline simulation outputs. Performance measurements cover repeated `lap_time(path)` calls on precomputed geometry, with plotting and file I/O outside the timed region.

Full analytical comparisons, real-data results, data-integrity hashes, numerical decisions, and test outcomes are in `docs/phase1_validation.md`. Interface details are in `docs/interfaces.md`.


## Phase 2 optimisation

The objective is `F = T + lambda*S`, where `T` is simulated lap time and `S` is mean absolute change in signed curvature between adjacent samples. Closed paths include the last-to-first difference. The frozen weight in `configs/vehicle.yaml` is `692.8709285910452 s*m`, calibrated once to contribute 0.75% of the Spielberg centreline lap time. The same value is used for every real-track method and candidate. `fitness.calibrate_smoothness()` returns the measured inputs and weight deterministically. Near-zero curvature variation returns zero weight with an explicit diagnostic. The saved record is `results/baselines/smoothness_calibration.json`.

`Fitness(track, vehicle, mode="penalty")` supports reject, penalty, and repair. Penalty adds `1000*V` seconds, where `V` is the existing sample-summed mixture of boundary and curvature excesses. An aggregate excess of 0.001 therefore costs one second. This numerical convention is tied to the geometry units and sampling resolution. Repair shrinks a copied gene array by 0.9 up to ten times using geometry checks, then simulates the first valid path. Reject returns infinity for infeasible paths. Malformed candidates and failed simulations return infinity with a diagnostic in `last_result`.

Every external fitness call counts once. `last_effective_genes` identifies the actual evaluated candidate, and `last_result` separately exposes objective, raw simulation time, validity, violation, smoothness, repair count, and diagnostics. Every optimiser retains effective genes after repair. Baselines and final verification have independent fitness instances and separately reported costs.

The three algorithms share `Optimiser(fitness, n, budget, seed, progress_callback=None, stop_event=None)`. A fresh fitness with zero evaluations is required. `budget_left()` equals `budget - fitness.evaluations`. History records `(evaluations, best_so_far)` after every call. Initialisation, restarts, and SA calibration consume the search budget. Copied GA elites consume zero evaluations. A zero budget or a stop before the first evaluation returns `(None, inf)`. A callback can set the supplied stop event to end a run after the current evaluation.

- `HillClimbing` starts at the centreline, mutates three distinct controls with sigma 0.1, accepts strict improvements, and restarts after 200 unsuccessful neighbours. Restart genes use sigma 0.3.
- `SimulatedAnnealing` starts at the centreline and uses the same neighbour operator. Up to 50 counted calibration moves set temperature for an 80% mean worsening-move acceptance rate. Small budgets reserve at least half the remaining calls for search. If calibration has no finite positive differences, the configured fallback is 1 objective-second. Geometric cooling reaches 0.001 of the initial temperature over the remaining search calls. Global best includes calibration candidates.
- `GeneticAlgorithm` uses 40 individuals with the centreline first. YAML switches tournament or rank-based roulette selection, uniform or BLX-alpha crossover, fixed or decreasing mutation, and elitism. Default crossover rate is 0.9, BLX alpha 0.3, independent mutation probability 0.1, sigma 0.15 with a 0.02 floor, and two elites. Equal roulette objectives share rank weights. All-elite populations are rejected because they leave no offspring evaluations.

Settings live in `configs/fitness.yaml`, `configs/hill_climbing.yaml`, `configs/annealing.yaml`, and `configs/ga.yaml`. Algorithms accept a keyword-only `config` dictionary or YAML path overlay. Unknown and invalid settings raise `ValueError`. `decreasing_mutation: false` selects fixed mutation, preserving the existing GA configuration key.

```powershell
.\.venv\Scripts\python.exe -m apexline.baselines
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --track spielberg --budget 300 --seed 42
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --track spielberg --budget 3000 --seed 42
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --track monza --budget 300 --seed 42
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --methods hill_climbing --mode repair
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --methods annealing
.\.venv\Scripts\python.exe -m experiments.demo_phase2 --methods genetic
.\.venv\Scripts\python.exe -m pytest tests/ -v -o cache_dir=results/.pytest_cache
```

The default demonstration uses Spielberg, seed 42, penalty mode, and 300 evaluations per method. It recomputes independent baselines, runs each selected optimiser, and verifies returned genes with a separate fitness instance. Validity gates raw lap-time and improvement reporting. The larger budget is selected explicitly with `--budget 3000`.

Baseline JSON and CSV files are saved under `results/baselines/`. The shortest-path reference uses bounded L-BFGS-B from three deterministic starts, minimizes geometric length plus a feasibility penalty, retains the shortest feasible visited geometry, and checks repaired endpoints. Failed or infeasible L-BFGS-B endpoints trigger deterministic feasible coordinate refinement, testing both directions and reducing the step to 0.0001 after stationary sweeps. Original solver status, fallback status, and overall resolution are saved for every start. It is a local geometric search. Its lap time can exceed the centreline time.

`results/phase2_validation/phase2_summary.csv` contains track, method, seed, budget, mode, raw valid lap time, objective, validity, violation, evaluation counts, runtime, verification count, and improvement percentage. Each solution JSON includes genes, complete best-so-far history, algorithm configuration, and result metadata. Infinite objectives are represented by JSON null in exported histories and result fields, preserving invalid-run records. Repeating the same track/method/seed/budget/mode replaces that summary entry and its solution file. Other run entries are retained.

The controlled circle sanity check uses zero drag, downforce, and smoothness weight to isolate the radius/lap-time relationship. Real-track comparisons use the frozen calibrated weight. Validation details and measured outcomes are in `docs/phase2_validation.md`.

## Phase 3 experiments

The experiment framework uses the existing simulator and optimizers. Each run has fresh objects, an explicit seed, a fixed evaluation budget, and an independently reconstructed final solution. Raw valid lap time is separate from the penalized/smoothed objective. See `docs/phase3_validation.md` for the measured study and its limitations.

The Phase 3 tuning selection changes GA population size from 40 to 20 and SA initial acceptance from 0.8 to 0.6. HC retains its Phase 2 defaults. All other algorithm settings remain as described above. These selected YAML settings now govern default optimizer construction; the earlier Phase 2 description records the original reference settings.

```powershell
.\.venv\Scripts\python.exe -m experiments.run_experiments --smoke --workers 2 --resume
.\.venv\Scripts\python.exe -m experiments.run_experiments --config configs/experiments.yaml --resume
.\.venv\Scripts\python.exe -m experiments.run_experiments --experiment main --resume
.\.venv\Scripts\python.exe -m experiments.run_experiments --experiment constraints --resume
.\.venv\Scripts\python.exe -m experiments.run_experiments --experiment ga_operators --resume
.\.venv\Scripts\python.exe -m experiments.run_experiments --validate
.\.venv\Scripts\python.exe -m experiments.validate_phase3
.\.venv\Scripts\python.exe -m experiments.stats
.\.venv\Scripts\python.exe -m pytest tests/ -q -o cache_dir=results/.pytest_cache
```

`--workers 1` selects serial execution; the default is two spawned workers. Only the parent writes results, under an exclusive output-directory lock. CSV rows have a stable sort order. Runtime measures optimization only; initialization of track objects, baseline evaluation, independent final verification, and persistence are outside that timer. Verification does not consume the search budget.

`configs/experiments.yaml` defines the matrix. Method identifiers are `genetic`, `hill_climbing`, and `annealing`. The selected common budget is 1,000 evaluations, with 24 controls. Final seeds 0–19 are disjoint from development seeds 100–104. The mandatory batches contain 120 main comparisons, 60 constraint comparisons, and 100 operator comparisons. Optional control-point and Silverstone studies were not included.

`experiments/benchmark_experiments.py` measures 1,000 real GA evaluations on each track. `experiments/tune_experiments.py` tests the five configurations per method in `configs/tuning.yaml` using development seeds, ranks validity first then median valid raw lap time, writes selected algorithm YAMLs, and creates `results/phase3_validation/frozen_config.json` before final runs. These are study-creation commands; they intentionally refuse to overwrite an existing benchmark or freeze. The initial and frozen source/configuration copies are retained under `results/phase3_validation/`. `requirements-lock.txt` records the installed packages.

A run ID hashes the experiment, track, method, variant, seed, budget, control count, mode, full numeric settings, source hashes, processed-data hashes, and numerical environment. `results/raw/runs/<run_id>.json` links each row to its specification and checksums. Histories are `results/raw/histories/<run_id>.npz` with `evaluations` and `best_so_far`; best genes are `results/raw/genes/<run_id>.npz`. Both include identity metadata. JSON is written last as the completion marker after atomic NPZ writes.

Resume verifies checksums, history monotonicity, counts, and reconstruction before reusing a result. Frozen runs from the previous layout retain their original source keys. The SHA-256 pairs in `experiments/legacy_sources.json` identify the verified relocation of those files. New studies fingerprint the files at their current paths. Missing/corrupt artifacts are rerun, with corrupt bundles retained in `quarantine/`. Changed configurations have distinct IDs; previous CSV views are archived and their per-run files retained. A run without `--resume` refuses to replace verified results. Smoke outputs use a separate directory. Editing frozen numerical source/data causes validation to fail explicitly; use a separately documented study/configuration and output directory for intentional changes.

Statistics validate the complete matrix and every saved solution before analysis. Time summaries exclude invalid solutions while validity rates retain all runs in their denominator. Standard deviation uses `ddof=1`. Pairwise two-sided Mann–Whitney tests use valid raw times, separately per track, with `p < 0.05/3`; at least five valid observations per group are required. Shared seed labels do not make these paired observations. The tables include median differences, and convergence tables retain objective milestones and evaluation counts to 90% of each run's own improvement; the latter alone is not an absolute ranking of solution quality.

## Phase 4 desktop application

Launch the Tkinter/ttk application with the existing environment:

```powershell
.\.venv\Scripts\python.exe main.py
# Or, after activating .venv:
python main.py
```

The track selector discovers local processed CSVs (currently Spielberg and Monza). Choose Centreline, Genetic Algorithm, Hill Climbing, Simulated Annealing, or Compare All. The resizable dark interface contains Track Animation, Racing Line Comparison, Convergence, Speed Profile, and Results tabs, plus persistent controls and status information.

For a centreline lap, select the track and press **Play Lap** after preparation finishes. With **Load saved result** selected, choosing an algorithm automatically loads its first compatible saved run, including the convergence history, and enables **Play Lap**. Use **Load Saved Result** to load another listed choice. **Run Optimization** is available for every algorithm and starts a new run even when browsing saved results; it switches the source to **Run new optimization**. Select that source first if you want to edit the new-run budget. The defaults are 3,000 evaluations, seed 0, 24 controls, and penalty mode. Saved choices are filtered by track, algorithm, seed, control count, and mode; their own budget is displayed in the choice. When no history exists, the Convergence tab explains how to load or generate one.

Phase 3 records are read from `results/raw/runs/` with their checksummed gene/history NPZ files. The loader reconstructs geometry, validity, objective, raw lap time, and the speed profile. Incompatible simulator settings, changed numerical sources/data/environment, missing artifacts, and invalid solutions produce a clear error. Summary CSV numbers alone cannot produce an animation. The original Phase 3 results are never overwritten. GUI session exports can also be reloaded through the saved-run selector.

**Compare All** uses the selected source. Saved comparisons use valid Phase 3 main-comparison records with the selected seed, the same budget and snapshot, and matching track/control/mode settings. New comparisons run all three existing optimizers with one seed, budget and simulator snapshot. The centreline and three algorithm cars share one simulated clock; each freezes at its own finish time. Invalid results are excluded from ranking. Interrupted comparisons show partial results without declaring a final winner.

Playback supports 1×, 2×, 5× (default), 10× and 20×, with Play, Pause/Resume, Restart and Stop Playback. Cars follow the actual speed profiles; timing uses `2*ds/(v_i+v_j)` for every segment, including the closing segment. A delayed frame affects visual smoothness, not simulated lap duration. The single-method timer clamps to that method's exact time; Compare All displays the shared clock and each car's status. Speed is shown in km/h and distance in metres. These are **simulated lap times from a simplified point-mass model, not official F1 telemetry**.

Optimization runs in a non-daemon background thread with throttled progress events. **Stop Optimization** requests cancellation and retains the available best-so-far result; **Stop Playback** only affects playback. Closing requests cancellation and polls for safe completion without blocking the Tk event loop. Convergence shows objective versus evaluation count, independently of lap playback. Plot toolbars provide zoom/pan. Racing-line checkboxes toggle overlays, and the speed chart marks centreline braking/acceleration regions.

**Save Results** creates a unique timestamped directory under `results/gui/` containing `results.csv`, per-method NPZ genes/history/path/speed/timing arrays, and a checksummed `manifest.json` with complete configurations. The Results tab separates raw lap time, objective, optimizer runtime, validity, evaluation counts, seed, mode, length and centreline improvement. Scroll its table horizontally to see every field.

Troubleshooting: use the `.venv` Python if imports fail; install Tk support if your Python distribution lacks it; run `python -m apexline.prepare_tracks` if processed data is absent; select another saved seed or run a new optimization when a saved solution is invalid or incompatible. Technical errors are logged in `results/gui/application.log`. Display-dependent tests require an unlocked graphical desktop and are not silently skipped.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -v -o cache_dir=results/.pytest_cache
```

GUI regression checks run through `tests/test_gui_*.py` and `tests/test_lap_animator.py`. The one-time Phase 4 validation script and both historical report generators were removed; all phase-wise reports in `docs/` remain preserved historical records. `tests/surrogate_fitness.py` supplies the test-only Phase 0/track surrogate. `experiments/demo_phase2.py` remains the parameterized Phase 2 baseline/optimization export CLI, and `experiments/validate_phase3.py` and `experiments/benchmark_experiments.py` remain part of the reproducible study workflow.
