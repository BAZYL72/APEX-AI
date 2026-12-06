from dataclasses import replace
import numpy as np
import pytest
from apexline.data_loader import get_track
from apexline.preprocess import preprocess_track
from apexline.prepare_tracks import track_from_frame
from apexline.test_tracks import create_circle_track, create_straight_track
from apexline.track import Path
from apexline.vehicle import VehicleModel


def centre(track):
    return track.path_from_offsets(np.zeros(track.n_control_points))


def analytical(**kwargs):
    return VehicleModel({'drag_coeff':0, 'downforce_k':0, **kwargs})


def assert_constraints(model, path, speeds):
    assert np.all(speeds >= 0)
    assert np.all(speeds <= model.corner_speed(path.kappa)+1e-9)
    upstream = speeds if path.closed else speeds[:-1]
    downstream = np.roll(speeds,-1) if path.closed else speeds[1:]
    assert np.all(downstream**2 <= upstream**2 + 2*np.maximum(0,model.max_accel-model.drag_coeff*upstream**2)*path.ds + 1e-8)
    assert np.all(upstream**2 <= downstream**2 + 2*(model.max_brake+model.drag_coeff*downstream**2)*path.ds + 1e-8)


def rotate(path, shift):
    arrays = [np.roll(getattr(path,name),shift) for name in ('x','y','ds','kappa','u')]
    x,y,ds,kappa,u = arrays
    return Path(x,y,ds,np.r_[0,np.cumsum(ds[:-1])],kappa,u)


def test_circle_analytical():
    path = centre(create_circle_track())
    model = analytical()
    expected = np.sqrt(1.6*9.81*100)
    assert model.speed_profile(path) == pytest.approx(np.full(len(path.x),expected), rel=1e-6)
    assert model.lap_time(path) == pytest.approx(2*np.pi*100/expected,rel=1e-5)


@pytest.mark.parametrize('initial', [0, 25, 95])
def test_straight_starts(initial):
    path = centre(create_straight_track())
    model = VehicleModel({'drag_coeff':0,'downforce_k':0,'v_max':1000 if initial != 95 else 95},initial_speed=initial)
    expected = 1000/95 if initial == 95 else (np.sqrt(initial**2+2*12*1000)-initial)/12
    assert model.lap_time(path) == pytest.approx(expected, abs=1e-10)
    assert model.speed_profile(path)[0] == initial
    assert_constraints(model,path,model.speed_profile(path))


def test_grid_and_grip():
    coarse = centre(create_circle_track(n_points=100))
    fine = centre(create_circle_track(n_points=1000))
    model = analytical()
    assert abs(model.lap_time(coarse)/model.lap_time(fine)-1) < 0.005
    assert analytical(mu=2).lap_time(fine) < model.lap_time(fine)


@pytest.mark.parametrize('name', ['spielberg','monza'])
def test_real_cyclic_integration(name):
    track = track_from_frame(preprocess_track(get_track(name)))
    path = centre(track)
    model = VehicleModel()
    speeds = model.speed_profile(path)
    assert track.violations(path) == 0
    assert np.all(speeds > 0)
    assert_constraints(model,path,speeds)
    lap = model.lap_time(path)
    assert np.isfinite(lap) and lap > 0
    assert model.lap_time(path) == lap
    for shift in [1, len(path.x)//3, len(path.x)-1]:
        assert abs(model.lap_time(rotate(path,shift))-lap) < 1e-6
    delta = np.roll(speeds,-1)-speeds
    assert np.any(delta > 0.1) and np.any(delta < -0.1)
    # The minimum-speed corner has braking on approach and acceleration after it.
    corner = np.argmin(speeds)
    assert speeds[(corner-5)%len(speeds)] > speeds[corner]
    assert speeds[(corner+5)%len(speeds)] > speeds[corner]
    assert np.max(np.abs(path.kappa[[0,1,-2,-1]])) < 0.1


@pytest.mark.parametrize('key,value', [('mu',0),('g',0),('max_accel',-1),('max_brake',0),('v_max',0),('margin',-1),('kappa_max',0),('drag_coeff',-1),('downforce_k',-1),('smoothness_weight',None),('mu',np.inf),('mu',True)])
def test_invalid_configuration(key,value):
    with pytest.raises(ValueError):
        VehicleModel({key:value})


def test_solver_errors_and_corner_formula():
    model = VehicleModel()
    kappa = np.array([0, model.mu*model.downforce_k*model.g, 0.01, -0.01])
    expected = np.sqrt(model.mu*model.g/(0.01-model.mu*model.downforce_k*model.g))
    assert model.corner_speed(kappa) == pytest.approx([95,95,expected,expected])
    path = centre(create_straight_track())
    with pytest.raises(ValueError,match='zero speed'):
        VehicleModel({'max_accel':0},initial_speed=0).lap_time(path)
    with pytest.raises(ValueError,match='Initial speed'):
        VehicleModel(initial_speed=95).speed_profile(replace(path,kappa=np.full_like(path.kappa,0.1)))
    with pytest.raises(ValueError):
        model.speed_profile(replace(path,ds=path.ds[:-1]))
    real = centre(track_from_frame(preprocess_track(get_track('monza'))))
    with pytest.raises(RuntimeError,match='converge'):
        VehicleModel(max_iterations=1).speed_profile(real)
