# Phase 1 validation

Executed on 14 November 2026 using the existing Windows Python 3.14.7 virtual environment.

## Analytical validation

Drag and downforce are zero for all analytical circle and straight cases. The circle has radius 100 m, base grip 1.6, and gravity 9.81 m/s^2. The rest-start straight uses a finite 1000 m/s cap. The circle uses 1000 samples unless specified. Rotation validation uses both real circuits with default vehicle settings and three distinct rotations per circuit.

| Test | Expected | Actual | Error | Status |
|---|---|---|---|---|
| Circle speed | 39.618177646 m/s | 39.618177646 m/s | 0.000e+00 m/s | Pass |
| Circle lap time | 15.859349623 s | 15.859323535 s | 0.000026088 s | Pass |
| Flying-start straight | 10.526315789 s | 10.526315789 s | 1.776e-15 s | Pass |
| Straight from rest | 12.909944487 s | 12.909944487 s | 1.776e-15 s | Pass |
| Rotated closed path | Difference <1e-6 s | 1.421e-14 s maximum across both circuits | 1.421e-14 s | Pass |
| Grid refinement | Difference <0.5% | 15.856740993 / 15.859323535 s (100 / 1000 samples) | 0.016284062% | Pass |
| Increased grip | Time decreases for mu 1.6 to 2.0 | 15.859323535 to 14.185010201 s | 1.674313334 s decrease | Pass |

## Real-track results

Each path uses 24 zero-valued controls. Evaluation time is the average of 100 warm `lap_time(path)` calls, including path validation and speed solving. Geometry construction, file I/O, and plotting occur outside this timer. Runtime varies with machine load.

| Track | Raw points | Processed points | Length (m) | Lap time (s) | Evaluation time (ms) | Valid |
|---|---|---|---|---|---|---|
| Spielberg | 864 | 864 | 4315.242767 | 82.579428568 | 7.761229 | Yes |
| Monza | 1159 | 1159 | 5789.795397 | 97.391285608 | 4.402385 | Yes |

| Track | Raw loop length (m) | Length change | Mean chord spacing (m) | Closing chord (m) | Per-side width range (m) |
|---|---|---|---|---|---|
| Spielberg | 4315.447193 | -0.004737086% | 4.994494 | 4.994731 | 4.743330 to 6.961849 |
| Monza | 5790.201867 | -0.007019960% | 4.995509 | 4.995860 | 3.645019 to 6.194639 |

| Track | Minimum speed (m/s) | Mean sample speed (m/s) | Maximum speed (m/s) | Peak absolute curvature (1/m) | Maximum seam curvature (1/m) |
|---|---|---|---|---|---|
| Spielberg | 13.446226 | 60.455001 | 95.000000 | 0.087127608 | 0.000005616 |
| Monza | 14.144944 | 70.409407 | 95.000000 | 0.078762757 | 0.000344449 |

## Numerical findings

The initial three-point derivative result at Spielberg sample 280, about 1398 m into the lap, reached 0.100810347 1/m after resampling. The corresponding raw peak was 0.10125023 1/m. This localized peak occurred away from the seam. Applying the specified three-sample curvature filter consistently across all paths reduced the processed peak to 0.087127608 1/m. Coordinate geometry and the 0.1 1/m curvature bound retain their specified definitions. The filter is periodic for closed paths and edge-padded for open paths.

The preprocessing tolerance is 0.1% relative loop-length error. The measured differences above are much smaller. The final chord is comparable to interior sample spacing. Both datasets have finite coordinates, positive widths, and valid zero-offset paths. The speed constraints are checked on every segment, including the closing segment. Automated tests verify positive bounded speeds, braking before the minimum-speed corner, acceleration afterward, and exactly reproducible repeated results.

The original NumPy-scalar implementation benchmarked at 16.056689 ms for Spielberg and 8.434214 ms for Monza in one demonstration run. Profiling 100 Spielberg evaluations attributed 1.027 s of 1.238 s to the speed-profile routine's own work. Replacing scalar indexing arithmetic inside its sequential loops with Python float lists lowered the measured evaluation times to the values above. Vectorized corner limits and final verification use NumPy. The lap times were identical before and after this change.

## Executed acceptance checks

- `python prepare_tracks.py` generated both processed CSVs and both boundary figures.
- `python demo_phase1.py` generated both speed plots and finite deterministic centreline lap times.
- `python -m pytest tests/ -v` passed all 67 tests in 4.36 s, including five original Phase 0 tests, with a cache-access warning from the pre-existing `.pytest_cache` directory.
- `python -m pytest tests/ -v -o cache_dir=results/.pytest_cache` passed all 67 tests in 5.38 s without warnings.
- The four PNGs were visually inspected. Export uses tight bounding boxes to include titles and axis labels, equal aspect for boundaries, and 200 DPI.

The final suite adds a regression check that StubFitness counts and rejects a geometrically collapsed candidate. The suite covers local CSV formats and malformed rows, numeric validation, missing data, closure duplicates, periodic resampling, signed curvature, spline overshoot detection, control counts, open geometry, invalid configurations, solver nonconvergence, impossible starts, analytical physics, rotation invariance, grid refinement, grip sensitivity, and real-track cyclic constraints.

## Data integrity

The following SHA-256 values were verified against the values recorded before implementation.

| Raw file | SHA-256 |
|---|---|
| Monza.csv | 4B5993986E67950DF1B89EFA03A4DF02127F07B7213985917F0BAD27AD3D48B6 |
| Spielberg.csv | 277B2854C4323021B10B6B63EBFE6A6CC971F494C0728202E910D67D7D65DC8C |

## Modeling scope and limitations

Existing numeric configuration values were retained. The model independently enforces lateral grip and longitudinal acceleration/braking, with simplified speed-dependent grip and drag. Elevation, banking, combined-force limits, gears, tyre temperature, and transient dynamics are omitted. Curvature filtering influences tight corners and deserves resolution studies for future optimisation work. Bounds are checked at the sampled path points. Exact source URLs, retrieval dates, and licence metadata were absent from the supplied repository and remain unverified.

Signed curvature and open-path `ds` of length N-1 are documented Phase 1 extensions required for turning direction and genuine open tracks. Closed-path array shapes and public evaluation methods remain compatible with Phase 0 callers.

**PHASE 1 COMPLETE — ALL ACCEPTANCE CHECKS PASSED**



