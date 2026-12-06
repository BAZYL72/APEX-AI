from dataclasses import replace
import numpy as np
import pytest
from apexline.track import Track
from surrogate_fitness import StubFitness
from apexline.test_tracks import create_circle_track, create_straight_track


@pytest.mark.parametrize('count', [3, 12, 24, 48])
def test_circle_geometry(count):
    track = create_circle_track(n_control_points=count)
    path = track.path_from_offsets(np.zeros(count))
    np.testing.assert_array_equal(path.x, track.x)
    np.testing.assert_array_equal(path.y, track.y)
    assert path.kappa == pytest.approx(np.full(1000, 0.01), rel=1e-6)
    assert path.length == pytest.approx(2*np.pi*100, rel=1e-5)
    np.testing.assert_allclose(path.s, np.r_[0,np.cumsum(path.ds[:-1])])
    assert path.ds[-1] == pytest.approx(path.ds[0])
    assert track.path_from_offsets(np.ones(count)).length < path.length
    assert track.path_from_offsets(-np.ones(count)).length > path.length
    assert track.violations(path) == 0


@pytest.mark.parametrize('genes', [np.zeros(23), np.full(24,1.01), np.full(24,np.nan), np.zeros((24,1))])
def test_bad_genes(genes):
    with pytest.raises(ValueError):
        create_circle_track().path_from_offsets(genes)


def test_periodic_spline_and_overshoot():
    track = create_circle_track()
    genes = np.cos(np.arange(24)*2*np.pi/24) * 0.5
    path = track.path_from_offsets(genes)
    assert path.u == pytest.approx(0.5*np.cos(track.s/track.length*2*np.pi), abs=1e-5)
    genes = np.ones(24)
    genes[0] = -1
    path = track.path_from_offsets(genes)
    assert np.max(path.u) > 1.01
    assert track.violations(path) > 0


def test_curvature_and_invalid_paths():
    track = create_circle_track(radius=5)
    path = track.path_from_offsets(np.zeros(24))
    assert track.violations(path) > 0
    for invalid in [replace(path, s=path.s+1), replace(path, ds=np.zeros_like(path.ds)), replace(path,kappa=np.full_like(path.kappa,np.nan))]:
        assert track.violations(invalid) == float('inf')


def test_open_straight():
    track = create_straight_track()
    path = track.path_from_offsets(np.zeros(24))
    assert not path.closed
    assert len(path.ds) == len(path.x)-1
    assert path.s[-1] == path.length == 1000
    assert path.kappa == pytest.approx(np.zeros(len(path.x)), abs=1e-12)
    assert track.control_s[[0,-1]] == pytest.approx([0,1000])
    assert track.path_from_offsets(np.ones(24)).y == pytest.approx(np.full(len(path.x),4))
    assert track.path_from_offsets(-np.ones(24)).y == pytest.approx(np.full(len(path.x),-4))


def test_degenerate_candidate_is_rejected_by_stub():
    fitness = StubFitness(create_circle_track(radius=4))
    assert fitness(np.ones(24)) == float('inf')
    assert fitness.evaluations == 1


@pytest.mark.parametrize('kwargs', [{'margin_m':-1}, {'margin_m':5}, {'kappa_max':np.nan}, {'n_control_points':2}, {'n_control_points':3.5}])
def test_track_config(kwargs):
    with pytest.raises(ValueError):
        Track([0,5,10],[0,0,0],[5,5,5],[5,5,5],closed=False,**kwargs)
