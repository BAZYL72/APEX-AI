"""Precomputed simulator trajectories and a GUI-independent shared playback clock."""
from dataclasses import dataclass
import time
import numpy as np
from apexline.track import validate_path


@dataclass(frozen=True)
class LapSample:
    x: float
    y: float
    heading: float
    speed_kmh: float
    elapsed: float
    distance: float
    progress: float
    finished: bool


class LapTrajectory:
    def __init__(self, path, speeds, lap_time):
        validate_path(path)
        speeds = np.asarray(speeds, dtype=float)
        if speeds.shape != path.x.shape or not np.isfinite(speeds).all() or np.any(speeds < 0):
            raise ValueError('Speed profile must contain finite, nonnegative speeds matching the path.')
        if not np.isfinite(lap_time) or lap_time <= 0:
            raise ValueError('Simulated lap time must be finite and positive.')
        self.points = np.column_stack((path.x, path.y))
        self.speeds = speeds.copy()
        self.ds = path.ds.copy()
        self.closed = path.closed
        self.next_indices = (np.arange(len(self.ds)) + 1) % len(speeds)
        sums = speeds[:len(self.ds)] + speeds[self.next_indices]
        if np.any(sums <= 0):
            raise ValueError('A segment cannot be traversed at zero endpoint speeds.')
        self.segment_times = 2 * self.ds / sums
        self.times = np.r_[0., np.cumsum(self.segment_times)]
        if abs(self.times[-1] - lap_time) >= 1e-6:
            raise ValueError('Animation timing does not match VehicleModel.lap_time.')
        self.total_time = float(lap_time)
        self.times[-1] = self.total_time
        self.distances = np.r_[0., np.cumsum(self.ds)]
        self.length = float(self.ds.sum())

    @classmethod
    def from_vehicle(cls, path, vehicle):
        return cls(path, vehicle.speed_profile(path), vehicle.lap_time(path))

    def sample(self, elapsed):
        if not np.isfinite(elapsed):
            raise ValueError('Playback time must be finite.')
        t = float(np.clip(elapsed, 0, self.total_time))
        index = min(len(self.ds)-1, int(np.searchsorted(self.times, t, side='right')-1))
        fraction = (t-self.times[index]) / (self.times[index+1]-self.times[index])
        a, b = self.points[index], self.points[self.next_indices[index]]
        point = a + fraction*(b-a)
        speed = self.speeds[index] + fraction*(self.speeds[self.next_indices[index]]-self.speeds[index])
        distance = min(self.length, self.distances[index]+fraction*self.ds[index])
        return LapSample(float(point[0]), float(point[1]), float(np.arctan2(*(b-a)[::-1])),
                         float(speed*3.6), t, float(distance), float(100*distance/self.length),
                         t >= self.total_time)


class LapAnimator:
    """One monotonic clock for any number of trajectories; no Tk dependency."""
    def __init__(self, trajectories, speed=5, clock=time.perf_counter):
        if not trajectories:
            raise ValueError('At least one valid lap is required.')
        self.trajectories = dict(trajectories)
        self.duration = max(t.total_time for t in trajectories.values())
        self.clock = clock
        self.elapsed = 0.
        self.state = 'ready'
        self._anchor = None
        self.set_speed(speed)

    def tick(self):
        if self.state == 'playing':
            now = self.clock()
            self.elapsed = min(self.duration, self.elapsed + max(0., now-self._anchor)*self.speed)
            self._anchor = now
            if self.elapsed >= self.duration:
                self.state = 'finished'
        return {name: trajectory.sample(self.elapsed) for name, trajectory in self.trajectories.items()}

    def play(self):
        if self.state == 'finished':
            self.restart()
        if self.state != 'playing':
            self._anchor = self.clock()
            self.state = 'playing'

    def pause(self):
        self.tick()
        if self.state == 'playing':
            self.state = 'paused'

    def restart(self):
        self.elapsed, self.state, self._anchor = 0., 'ready', None

    def stop(self):
        self.restart()
        self.state = 'stopped'

    def set_speed(self, speed):
        if speed not in (1,2,5,10,20):
            raise ValueError('Playback speed must be 1, 2, 5, 10 or 20.')
        if hasattr(self, 'speed'):
            self.tick()
        self.speed = speed


def format_time(seconds):
    milliseconds = round(seconds*1000)
    return f'{milliseconds//60000:02d}:{milliseconds//1000%60:02d}.{milliseconds%1000:03d}'
