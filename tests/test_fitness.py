from dataclasses import replace
import numpy as np
import pytest
from apexline.fitness import Fitness, smoothness, calibrate_smoothness
from apexline.test_tracks import create_circle_track, create_straight_track
from apexline.vehicle import VehicleModel
from apexline.baselines import load_processed_track


def test_objective_calibration_and_determinism():
    vehicle = VehicleModel()
    track = load_processed_track('spielberg', vehicle)
    record = calibrate_smoothness(track, vehicle)
    assert record == calibrate_smoothness(track, vehicle)
    assert record['weight'] == pytest.approx(vehicle.smoothness_weight, rel=1e-12)
    fitness = Fitness(track, vehicle)
    genes = np.zeros(24)
    first = fitness(genes)
    assert fitness(genes) == first
    assert fitness.evaluations == 2
    assert first == pytest.approx(fitness.last_result.lap_time * 1.0075)
    assert first > fitness.last_result.lap_time
    assert fitness.last_result.valid


def test_smoothness_wrap_and_flat_calibration():
    track = create_straight_track(length=10,spacing=5)
    path = track.path_from_offsets(np.zeros(24))
    path = replace(path,kappa=np.array([1.,3.,2.]))
    assert smoothness(path) == 1.5
    assert smoothness(replace(path,closed=True)) == pytest.approx(4/3)
    assert calibrate_smoothness(track,VehicleModel())['weight'] == 0
    assert calibrate_smoothness(create_circle_track(),VehicleModel())['weight'] == 0


@pytest.mark.parametrize('genes', [np.zeros(23), np.full(24,np.nan),np.full(24,np.inf),np.full(24,2),['x']*24,None])
def test_malformed_counts(genes):
    fitness=Fitness(create_circle_track(),VehicleModel())
    assert fitness(genes) == float('inf')
    assert fitness.evaluations == 1
    assert not fitness.last_result.valid
    assert fitness.last_result.diagnostic
    assert fitness.last_effective_genes is None


@pytest.mark.parametrize('value', [np.nan,np.inf,0,-1])
def test_invalid_simulation_output(value):
    vehicle=VehicleModel()
    vehicle.lap_time=lambda path: value
    fitness=Fitness(create_circle_track(),vehicle)
    assert fitness(np.zeros(24)) == float('inf')
    assert fitness.evaluations == 1
    assert not fitness.last_result.valid


@pytest.mark.parametrize('kwargs',[{'mode':'unknown'},{'penalty_weight':-1},{'smoothness_weight':np.nan}])
def test_bad_fitness_settings(kwargs):
    with pytest.raises(ValueError):
        Fitness(create_circle_track(),VehicleModel(),**kwargs)
