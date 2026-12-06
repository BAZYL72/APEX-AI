"""Deterministic point-mass speed relaxation with cyclic segment constraints."""
from pathlib import Path as FilePath
from collections.abc import Mapping
import numpy as np
import yaml
from apexline.track import Path, validate_path

CONFIG_PATH = FilePath(__file__).resolve().parents[1] / 'configs' / 'vehicle.yaml'


class VehicleModel:
    def __init__(self, config=None, *, initial_speed=None, tolerance=1e-10, max_iterations=10000):
        with CONFIG_PATH.open(encoding='utf-8-sig') as stream:
            params = yaml.safe_load(stream)
        
        if config is not None:
            if isinstance(config, Mapping):
                overrides = dict(config)
            else:
                with FilePath(config).open(encoding='utf-8-sig') as stream:
                    overrides = yaml.safe_load(stream)
            if not isinstance(overrides, Mapping):
                raise ValueError('Vehicle configuration must be a mapping.')
            unknown = set(overrides) - set(params)
            if unknown:
                raise ValueError(f'Unknown vehicle parameters: {sorted(unknown)}')
            params.update(overrides)

        for key, value in params.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
                raise ValueError(f'{key} must be a finite number.')
            positive = key in ('mu', 'g', 'max_brake', 'v_max', 'kappa_max')
            if value < 0 or (positive and value == 0):
                raise ValueError(f'Invalid value for {key}: {value}')
            setattr(self, key, float(value))

        if initial_speed is not None and (not np.isfinite(initial_speed) or initial_speed < 0 or initial_speed > self.v_max):
            raise ValueError('initial_speed must be finite and in [0, v_max].')
        
        if not np.isfinite(tolerance) or tolerance <= 0:
            raise ValueError('Solver tolerance must be finite and positive.')
        
        if not isinstance(max_iterations, int) or max_iterations < 1:
            raise ValueError('max_iterations must be a positive integer.')
        
        self.initial_speed = initial_speed
        self.tolerance = tolerance
        self.max_iterations = max_iterations

    def corner_speed(self, kappa: np.ndarray) -> np.ndarray:
        # Algorithm:
        # 1. Calculate the denominator using absolute curvature, friction,
        #    downforce, and gravitational acceleration.
        # 2. Initialize squared speeds with the vehicle's maximum speed squared.
        # 3. Where the denominator is positive, calculate the friction-limited
        #    squared corner speed.
        # 4. Limit the calculated speeds to the vehicle's maximum speed.
        # 5. Take the square root to obtain the maximum allowable corner speeds.
        # 6. Return the corner speed limits.
        denominator = np.abs(kappa) - self.mu * self.downforce_k * self.g

        squared = np.full_like(denominator, self.v_max ** 2, dtype=float)

        np.divide(self.mu * self.g, denominator, out=squared, where=denominator > 0)

        return np.sqrt(np.minimum(squared, self.v_max ** 2))

    def speed_profile(self, path: Path) -> np.ndarray:
        # Algorithm:
        # 1. Validate the given path.
        # 2. Calculate the maximum allowable corner speed at every point.
        # 3. Convert speed limits into squared speeds.
        # 4. If the path is open:
        #    a. Determine the initial speed.
        #    b. Check that initial speed does not exceed the first corner speed.
        #    c. Fix the initial squared speed.
        # 5. Calculate the number of points and segments.
        # 6. Precompute twice the segment distances.
        # 7. Store acceleration, braking, and drag parameters.
        # 8. Repeat until convergence or maximum iterations are reached:
        #    a. Save the previous speed profile.
        #    b. Perform a forward acceleration pass:
        #       - Calculate the maximum reachable squared speed at the next point.
        #       - Reduce the next point's speed if it exceeds this limit.
        #    c. Perform a backward braking pass:
        #       - Calculate the maximum allowable upstream squared speed
        #         based on the downstream speed and braking capability.
        #       - Reduce the upstream speed if it exceeds this limit.
        #    d. Check whether the speed profile has converged within tolerance.
        # 9. Raise an error if the solver does not converge.
        # 10. For open paths, check whether the initial speed can be maintained
        #     while satisfying the upcoming braking requirements.
        # 11. Convert squared speeds into a NumPy array.
        # 12. Identify upstream and downstream speeds for every segment.
        # 13. Recalculate acceleration and braking constraints.
        # 14. Raise an error if any segment violates these constraints.
        # 15. Return the final speed profile by taking the square root.
        validate_path(path)
        limits = self.corner_speed(path.kappa)
        # Python floats avoid NumPy scalar dispatch inside sequential passes.
        squared = (limits ** 2).tolist()
        if not path.closed:
            start = limits[0] if self.initial_speed is None else self.initial_speed
            if start > limits[0] + self.tolerance:
                raise ValueError('Initial speed exceeds the first corner speed limit.')
            squared[0] = start ** 2
        n = len(squared)
        segments = len(path.ds)
        twice_ds = (2 * path.ds).tolist()
        accel, brake, drag = self.max_accel, self.max_brake, self.drag_coeff
        for _ in range(self.max_iterations):
            previous = squared.copy()
            for i in range(segments):
                j = (i + 1) % n
                allowed = squared[i] + max(0.0, accel - drag * squared[i]) * twice_ds[i]
                if squared[j] > allowed:
                    squared[j] = allowed
            for i in range(segments - 1, -1, -1):
                j = (i + 1) % n
                # Downstream speed evaluates the speed-dependent braking term.
                allowed = squared[j] + (brake + drag * squared[j]) * twice_ds[i]
                if squared[i] > allowed:
                    squared[i] = allowed
            if np.max(np.abs(np.subtract(previous, squared))) <= self.tolerance:
                break
        else:
            raise RuntimeError('Speed solver failed to converge within max_iterations.')
        if not path.closed and abs(squared[0] - start ** 2) > self.tolerance:
            raise ValueError('Initial speed cannot brake sufficiently for the upcoming path.')
        squared = np.asarray(squared)
        upstream = squared if path.closed else squared[:-1]
        downstream = np.roll(squared, -1) if path.closed else squared[1:]
        acceleration_bound = upstream + 2 * np.maximum(0, accel - drag * upstream) * path.ds
        braking_bound = downstream + 2 * (brake + drag * downstream) * path.ds
        if np.any(downstream > acceleration_bound + self.tolerance) or np.any(upstream > braking_bound + self.tolerance):
            raise RuntimeError('Speed solver returned an inconsistent segment constraint.')
        return np.sqrt(squared)

    def lap_time(self, path: Path) -> float:
        speeds = self.speed_profile(path)
        sums = speeds + np.roll(speeds, -1) if path.closed else speeds[:-1] + speeds[1:]
        if np.any(sums <= 0):
            raise ValueError('Path cannot be traversed with zero speed at both segment endpoints.')
        return float(np.sum(2 * path.ds / sums))
