"""Physical lap-time objective with deterministic constraints and diagnostics."""
from dataclasses import dataclass
import numpy as np
from apexline.configuration import load_config, number
from apexline.constraints import MODES, handle_constraints


def smoothness(path) -> float:
    differences = np.roll(path.kappa, -1) - path.kappa if path.closed else np.diff(path.kappa)
    return float(np.mean(np.abs(differences)))


def calibrate_smoothness(track, vehicle, fraction=0.0075) -> dict:
    """Return a reproducible calibration record. Flat curvature selects zero weight."""
    number('fraction', fraction, 0.005, 0.01)
    path = track.path_from_offsets(np.zeros(track.n_control_points))
    if track.violations(path) != 0:
        raise ValueError('Calibration centreline must be feasible.')
    lap = vehicle.lap_time(path)
    score = smoothness(path)
    if not np.isfinite(lap) or lap <= 0 or not np.isfinite(score):
        raise ValueError('Calibration requires finite lap time and smoothness.')
    weight = fraction * lap / score if score > 1e-12 else 0.0
    return {'lap_time': lap, 'smoothness': score, 'fraction': fraction,
            'weight': weight, 'status': 'calibrated' if weight else 'zero curvature variation; weight disabled'}


@dataclass
class Evaluation:
    objective: float = float('inf')
    lap_time: float | None = None
    smoothness: float | None = None
    violation: float = float('inf')
    valid: bool = False
    repairs: int = 0
    diagnostic: str = ''


class Fitness:
    def __init__(self, track, vehicle, mode='penalty', *, smoothness_weight=None, penalty_weight=None):
        if mode not in MODES:
            raise ValueError(f'Unknown constraint mode {mode!r}.')
        settings = load_config('fitness')
        self.smoothness_weight = vehicle.smoothness_weight if smoothness_weight is None else smoothness_weight
        self.penalty_weight = settings['penalty_weight'] if penalty_weight is None else penalty_weight
        number('smoothness_weight', self.smoothness_weight)
        number('penalty_weight', self.penalty_weight)
        self.track, self.vehicle, self.mode = track, vehicle, mode
        self.evaluations = 0
        self.last_effective_genes = None
        self.last_result = Evaluation()

    def __call__(self, genes) -> float:
        self.evaluations += 1
        constrained = handle_constraints(self.track, genes, self.mode)
        self.last_effective_genes = None if constrained.genes is None else constrained.genes.copy()
        result = Evaluation(violation=constrained.violation, repairs=constrained.repairs,
                            diagnostic=constrained.diagnostic)
        self.last_result = result
        if constrained.path is None or not np.isfinite(constrained.violation):
            return result.objective
        if constrained.violation > 0 and self.mode != 'penalty':
            return result.objective
        try:
            lap = float(self.vehicle.lap_time(constrained.path))
            score = smoothness(constrained.path)
            objective = lap + self.smoothness_weight * score
            if self.mode == 'penalty':
                objective += self.penalty_weight * constrained.violation
            if not np.isfinite(objective) or not np.isfinite(lap) or lap <= 0:
                raise ValueError('Nonfinite or nonpositive simulation output.')
        except (ValueError, TypeError, RuntimeError, FloatingPointError) as exc:
            result.diagnostic = str(exc)
            return result.objective
        result.objective, result.lap_time, result.smoothness = float(objective), lap, score
        result.valid = constrained.violation == 0
        return result.objective
