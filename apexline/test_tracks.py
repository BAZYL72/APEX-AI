"""Synthetic geometry for analytical validation. Circle travel is counterclockwise."""
import numpy as np
from apexline.track import Track


def create_circle_track(radius=100.0, width=10.0, n_points=1000, n_control_points=24):
    return Track.circle(radius, width / 2, n_points, n_control_points)


def create_straight_track(length=1000.0, width=10.0, spacing=5.0, n_control_points=24):
    if not np.isfinite(length) or length <= 0 or not np.isfinite(spacing) or spacing <= 0:
        raise ValueError('Length and spacing must be finite and positive.')
    x = np.linspace(0, length, max(3, int(np.ceil(length / spacing)) + 1))
    return Track(x, np.zeros_like(x), np.full_like(x, width / 2),
                 np.full_like(x, width / 2), n_control_points, closed=False)
