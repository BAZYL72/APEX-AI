import numpy as np
import pytest
from apexline.constraints import handle_constraints
from apexline.fitness import Fitness
from apexline.test_tracks import create_circle_track
from apexline.vehicle import VehicleModel


def invalid_genes():
    genes=np.ones(24)
    genes[0]=-1
    return genes


def test_modes_and_penalty_scaling():
    track=create_circle_track()
    vehicle=VehicleModel()
    genes=invalid_genes()
    path=track.path_from_offsets(genes)
    violation=track.violations(path)
    assert violation>0
    rejected=Fitness(track,vehicle,'reject')
    assert rejected(genes)==float('inf')
    assert rejected.evaluations==1
    penalty=Fitness(track,vehicle,'penalty',smoothness_weight=0,penalty_weight=1000)
    assert penalty(genes)==pytest.approx(vehicle.lap_time(path)+1000*violation)
    assert not penalty.last_result.valid
    assert 1000*0.001==1


def test_repair_geometry_only_and_immutable():
    track=create_circle_track()
    vehicle=VehicleModel()
    original=vehicle.lap_time
    calls=[]
    def counted(path):
        calls.append(path)
        return original(path)
    vehicle.lap_time=counted
    fitness=Fitness(track,vehicle,'repair')
    genes=invalid_genes()
    saved=genes.copy()
    value=fitness(genes)
    assert len(calls)==1 and fitness.evaluations==1
    assert 1<=fitness.last_result.repairs<=10
    np.testing.assert_array_equal(genes,saved)
    np.testing.assert_allclose(fitness.last_effective_genes,genes*0.9**fitness.last_result.repairs)
    assert fitness.last_result.valid
    assert Fitness(track,vehicle,'reject')(fitness.last_effective_genes)==value


def test_repair_exhaustion():
    track=create_circle_track(radius=5)
    vehicle=VehicleModel()
    vehicle.lap_time=lambda path: pytest.fail('Physics must not run for failed repair')
    fitness=Fitness(track,vehicle,'repair')
    assert fitness(np.zeros(24))==float('inf')
    assert fitness.last_result.repairs==10
    assert fitness.evaluations==1


def test_degenerate_geometry_is_rejected():
    track=create_circle_track(radius=4)
    result=handle_constraints(track,np.ones(24),'reject')
    assert result.path is None
    assert np.isinf(result.violation)
