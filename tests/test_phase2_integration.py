import numpy as np
import pytest
from apexline.baselines import load_processed_track
from apexline.fitness import Fitness
from apexline.optimisers import HillClimbing, SimulatedAnnealing, GeneticAlgorithm
from apexline.test_tracks import create_circle_track
from apexline.vehicle import VehicleModel


@pytest.mark.parametrize('cls',[HillClimbing,SimulatedAnnealing,GeneticAlgorithm])
@pytest.mark.parametrize('name,budget',[('circle',3000),('spielberg',300),('monza',60)])
def test_physical_optimisation_and_reproducibility(cls,name,budget):
    vehicle=VehicleModel({'drag_coeff':0,'downforce_k':0}) if name=='circle' else VehicleModel()
    track=create_circle_track(n_points=360) if name=='circle' else load_processed_track(name,vehicle)
    weight=0 if name=='circle' else vehicle.smoothness_weight
    baseline=Fitness(track,vehicle,smoothness_weight=weight)
    baseline_value=baseline(np.zeros(24))
    baseline_time=baseline.last_result.lap_time
    runs=[]
    for _ in range(2):
        fitness=Fitness(track,vehicle,smoothness_weight=weight)
        optimiser=cls(fitness,24,budget,42)
        genes,value=optimiser.optimise()
        verification=Fitness(track,vehicle,smoothness_weight=weight)
        assert verification(genes)==value
        assert verification.last_result.valid
        assert fitness.evaluations==budget
        if name in ('circle','spielberg'):
            assert value<baseline_value
            assert verification.last_result.lap_time<baseline_time
        if name=='circle':
            assert genes.mean()>0
        runs.append((genes,value,optimiser.history))
    np.testing.assert_array_equal(runs[0][0],runs[1][0])
    assert runs[0][1:]==runs[1][1:]
    # A separate seed gets a separate generator and starts from the centreline.
    independent=cls(Fitness(track,vehicle,smoothness_weight=weight),24,2,43)
    independent.optimise()
    assert independent.history[0][1]==baseline_value
