"""Deterministic geometry-only feasibility checks and bounded shrink repair."""
from dataclasses import dataclass
import numpy as np
from apexline.track import Path

MODES = ('reject', 'penalty', 'repair')


@dataclass
class ConstraintResult:
    genes: np.ndarray | None
    path: Path | None
    violation: float
    repairs: int = 0
    diagnostic: str = ''


def handle_constraints(track, genes, mode='penalty') -> ConstraintResult:
    if mode not in MODES:
        raise ValueError(f'Unknown constraint mode {mode!r}.')
    try:
        effective = np.array(genes, dtype=float, copy=True)
    except (ValueError, TypeError):
        return ConstraintResult(None, None, float('inf'), diagnostic='Genes must be numeric.')
    if effective.shape != (track.n_control_points,) or not np.isfinite(effective).all():
        return ConstraintResult(None, None, float('inf'), diagnostic='Wrong gene shape or nonfinite genes.')
    if np.any(np.abs(effective) > 1):
        return ConstraintResult(None, None, float('inf'), diagnostic='Genes exceed [-1, 1].')
    attempts = 10 if mode == 'repair' else 0
    for repairs in range(attempts + 1):
        path = None
        try:
            path = track.path_from_offsets(effective)
            violation = float(track.violations(path))
            if not np.isfinite(violation) or violation < 0:
                violation = float('inf')
        except (ValueError, FloatingPointError):
            violation = float('inf')
        if violation == 0:
            return ConstraintResult(effective, path, violation, repairs)
        if repairs < attempts:
            effective *= 0.9
    return ConstraintResult(effective, path, violation, repairs, 'Candidate remains infeasible.')
