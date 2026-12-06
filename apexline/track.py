
from dataclasses import dataclass
import numpy as np
from scipy.interpolate import CubicSpline


@dataclass(frozen=True)
class Path:
    x: np.ndarray #x-coord of the track
    y: np.ndarray #y-coord of the track
    ds: np.ndarray #distace between two line segments
    s: np.ndarray #cumulative distance from starting point
    kappa: np.ndarray #tells us how sharply the track bends (1/R) whr R is radius of the curvature
    u: np.ndarray #represent normalized positions between 0 and 1
    closed: bool = True #indicates whether the path is closed

    @property
    def length(self) -> float:
        return float(np.sum(self.ds)) #CALC total lenght of the path


def geometry(x, y, closed):
    
    points = np.column_stack([x, y]) #combines two array into 2D Array

    segments = np.diff(
        np.vstack([points, points[0]]) if closed else points, 
        axis=0
        )

    ds = np.linalg.norm(segments, axis=1)

    if np.any(ds <= 1e-12):
        raise ValueError('Degenerate path with zero-length segments')
    
    s = np.r_[0.0, np.cumsum(ds[:-1] if closed else ds)]

    return ds, s

#calculaet how each coordiantes change as per s
def derivative(values, s, length, closed):
    if closed:
        extended_s = np.r_[s[-1] - length, s, length] #so that NumPy can calculate derivatives at the boundaries

        extended_values = np.r_[values[-1], values, values[0]]

        return np.gradient(extended_values, extended_s, edge_order=2)[1:-1]
    #It estimates the slope at each point using neighboring values
    return np.gradient(values, s, edge_order=2)


def validate_path(path: Path) -> None:
    n = len(path.x)
    if n < 3 or any(np.shape(a) != (n,) for a in (path.x, path.y, path.s, path.kappa, path.u)):
        raise ValueError('Path sample arrays must have matching 1D shapes')
    if np.shape(path.ds) != (n if path.closed else n - 1,):
        raise ValueError('Path segment count does not match closure.')
    if not all(np.isfinite(a).all() for a in (path.x, path.y, path.s, path.ds, path.kappa, path.u)):
        raise ValueError('Path arrays must be finite.')
    ds, s = geometry(path.x, path.y, path.closed)
    if not np.allclose(ds, path.ds, rtol=1e-9, atol=1e-9) or not np.allclose(s, path.s, rtol=1e-9, atol=1e-9):
        raise ValueError('Path distances do not match geometry')


class Track:
    def __init__(self, x, y, w_tr_right_m, w_tr_left_m,
                 n_control_points: int = 24, margin_m: float = 1.0,
                 kappa_max: float = 0.1, closed: bool = True):
        # Algorithm:
        # 1. Convert coordinates and track widths into NumPy float arrays.
        # 2. Check that all arrays are 1D, have matching shapes, and at least 3 points.
        # 3. Check that all array values are finite.
        # 4. Validate margin and maximum curvature limits.
        # 5. Ensure both track widths are greater than the safety margin.
        # 6. Validate the number of control points.
        # 7. Calculate segment distances and cumulative distances using geometry().
        # 8. Calculate the total track length.
        # 9. Calculate tangent vectors using derivatives of x and y.
        # 10. Calculate tangent magnitudes and reject degenerate tangents.
        # 11. Calculate normalized normal vectors (nx, ny).
        # 12. Generate evenly spaced control point positions along the track.
        self.x, self.y, self.w_right, self.w_left = [np.array(a, dtype=float, copy=True) for a in (x, y, w_tr_right_m, w_tr_left_m)]
        if self.x.ndim != 1 or len(self.x) < 3 or any(a.shape != self.x.shape for a in (self.y, self.w_right, self.w_left)):
            raise ValueError('Centreline and widths must be matching 1D arrays with at least three points.')
        if not all(np.isfinite(a).all() for a in (self.x, self.y, self.w_right, self.w_left)):
            raise ValueError('Track arrays must be finite.')
        if not np.isfinite(margin_m) or margin_m < 0 or not np.isfinite(kappa_max) or kappa_max <= 0:
            raise ValueError('margin_m must be nonnegative and kappa_max positive, both finite.')
        if np.any(self.w_right <= margin_m) or np.any(self.w_left <= margin_m):
            raise ValueError('Both available half-widths must exceed the margin.')
        if isinstance(n_control_points, bool) or int(n_control_points) != n_control_points or n_control_points < 3:
            raise ValueError('At least three integer control points are required.')
        self.n_control_points = int(n_control_points)
        self.margin_m, self.kappa_max, self.closed = float(margin_m), float(kappa_max), bool(closed)
        ds, self.s = geometry(self.x, self.y, self.closed)
        self.length = float(ds.sum())
        tx = derivative(self.x, self.s, self.length, self.closed)
        ty = derivative(self.y, self.s, self.length, self.closed)
        norm = np.hypot(tx, ty)
        if np.any(norm <= 1e-12):
            raise ValueError('Degenerate centreline tangent.')
        self.nx, self.ny = -ty / norm, tx / norm
        self.control_s = np.linspace(0, self.length, self.n_control_points, endpoint=not self.closed)

    @classmethod
    def circle(cls, radius_m=100.0, half_width_m=5.0, n_samples=360, n_control_points=24):
        # Algorithm:
        # 1. Validate that the circle radius is finite and positive.
        # 2. Generate equally spaced angles between 0 and 2*pi.
        # 3. Calculate x-coordinates using radius * cos(angle).
        # 4. Calculate y-coordinates using radius * sin(angle).
        # 5. Create constant left and right track widths.
        # 6. Initialize and return a Track object using these values.
        if not np.isfinite(radius_m) or radius_m <= 0:
            raise ValueError('Circle radius must be finite and positive')
        
        angle = np.linspace(0, 2 * np.pi, n_samples, endpoint=False)
        return cls(radius_m * np.cos(angle), radius_m * np.sin(angle),
                   np.full(n_samples, half_width_m), np.full(n_samples, half_width_m), n_control_points)

    def path_from_offsets(self, genes: np.ndarray) -> Path:
        # Algorithm:
        # 1. Convert genes into a NumPy float array.
        # 2. Check that genes have the expected number of control points.
        # 3. Ensure all genes are finite and within [-1, 1].
        # 4. If the track is closed, create a periodic cubic spline.
        # 5. If the track is open, create a natural cubic spline.
        # 6. Evaluate the spline at the track's sample positions.
        # 7. Calculate lateral offsets using genes and available track widths.
        # 8. Calculate new x and y coordinates by shifting along normal vectors.
        # 9. Calculate segment distances and cumulative distances of the new path.
        # 10. Calculate the new path's total length.
        # 11. Calculate first derivatives of x and y.   
        # 12. Calculate second derivatives of x and y.
        # 13. Calculate the curvature denominator using tangent magnitudes.
        # 14. Reject paths with degenerate tangents.
        # 15. Calculate curvature using the parametric curvature formula.
        # 16. Apply light smoothing to curvature values.
        # 17. Create and return a Path object containing coordinates, distances,
        #     curvature, offsets, and closure information.
        genes = np.asarray(genes, dtype=float)
        if genes.shape != (self.n_control_points,):
            raise ValueError(f'Expected genes shape ({self.n_control_points},); got {genes.shape}.')
        if not np.isfinite(genes).all() or np.any(np.abs(genes) > 1):
            raise ValueError('Genes must be finite and within [-1, 1].')
        if self.closed:
            spline = CubicSpline(np.r_[self.control_s, self.length], np.r_[genes, genes[0]], bc_type='periodic')
        else:
            spline = CubicSpline(self.control_s, genes, bc_type='natural')
        u = spline(self.s)
        offset = u * np.where(u >= 0, self.w_left - self.margin_m, self.w_right - self.margin_m)
        x, y = self.x + offset * self.nx, self.y + offset * self.ny
        ds, s = geometry(x, y, self.closed)
        length = float(ds.sum())
        dx, dy = [derivative(a, s, length, self.closed) for a in (x, y)]
        ddx, ddy = [derivative(a, s, length, self.closed) for a in (dx, dy)]
        denominator = np.hypot(dx, dy) ** 3
        if np.any(denominator <= 1e-12):
            raise ValueError('Degenerate path tangent.')
        kappa = (dx * ddy - dy * ddx) / denominator
        # Light filtering of finite-difference curvature at the sampling scale.
        if self.closed:
            kappa = (np.roll(kappa, 1) + kappa + np.roll(kappa, -1)) / 3
        else:
            kappa = np.convolve(np.pad(kappa, 1, mode='edge'), np.ones(3) / 3, mode='valid')
        return Path(x, y, ds, s, kappa, u, self.closed)

    def violations(self, path: Path) -> float:
        try:
            validate_path(path)
        except (ValueError, TypeError):
            return float('inf')
        if path.closed != self.closed or path.x.shape != self.x.shape:
            return float('inf')
        return float(np.maximum(np.abs(path.u) - 1, 0).sum() +
                     np.maximum(np.abs(path.kappa) - self.kappa_max, 0).sum())
