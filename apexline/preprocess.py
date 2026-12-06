
import numpy as np
import pandas as pd
from apexline.data_loader import COLUMNS, validate_frame


def preprocess_track(df, spacing=5.0, smooth_window=3):

    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError('spacing must be finite and positive')
    
    if not isinstance(smooth_window, int) or smooth_window < 1 or smooth_window % 2 == 0:
        raise ValueError('smooth_window must be a positive odd integer')
    
    values = validate_frame(df).to_numpy()

    #to connect the start and end of the track, first and last point must be identical
    if np.linalg.norm(values[0, :2] - values[-1, :2]) <= 1e-12: #euclidean distance between first and last point
        if not np.allclose(values[0, 2:], values[-1, 2:]): #euclidean distance between the widhts of first and last point
            raise ValueError('Closing duplicate has conflicting widths')
        values = values[:-1]#remove the last point to prevent two points from getting counted twice
    
    if len(values) < 3:
        raise ValueError('At least three unique points are required')

    #now stack them in an array and at the last point and add the first point to the end again
    closed = np.vstack([values, values[0]])

    #now calc distances between consecutive points
    ds = np.linalg.norm(np.diff(closed[:, :2], axis=0), axis=1)
    #this calculates the total distance travelled from the starting point to every subsequent point, so the last segment is the total distance of the racing track
    distance = np.r_[0.0, np.cumsum(ds)]
    #determines how many points should be generated during resampling.
    count = max(3, int(np.ceil(distance[-1] / spacing)))

    if smooth_window > count:
        raise ValueError('Smoothing window exceeds sample count')
    
    grid = np.linspace(0, distance[-1], count, endpoint=False)

    result = pd.DataFrame({name: np.interp(grid, distance, closed[:, i]) for i, name in enumerate(COLUMNS)})
    for name in COLUMNS[2:]:
        widths = result[name].to_numpy()
        result[name] = sum(np.roll(widths, shift) for shift in range(-(smooth_window // 2), smooth_window // 2 + 1)) / smooth_window
    result.insert(0, 's_m', grid)

    validate_frame(result)

    return result
