"""Structural contracts for parallel development. No real physics here yet."""
from typing import Protocol, Tuple
import numpy as np
from track import Path


class TrackContract(Protocol):
    n_control_points: int
    def path_from_offsets(self, genes: np.ndarray) -> Path: ...
    def violations(self, path: Path) -> float: ...


class VehicleModelContract(Protocol):
    def speed_profile(self, path: Path) -> np.ndarray: ...
    def lap_time(self, path: Path) -> float: ...


class FitnessContract(Protocol):
    evaluations: int
    def __call__(self, genes: np.ndarray) -> float: ...


class OptimiserContract(Protocol):
    history: list
    def optimise(self) -> Tuple[np.ndarray, float]: ...
