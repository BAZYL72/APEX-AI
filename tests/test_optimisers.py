import threading
import numpy as np
import pytest
from apexline.optimisers import HillClimbing, SimulatedAnnealing, GeneticAlgorithm
from apexline.fitness import Fitness
from apexline.test_tracks import create_circle_track
from apexline.vehicle import VehicleModel

CLASSES=[HillClimbing,SimulatedAnnealing,GeneticAlgorithm]


class Quadratic:
    def __init__(self,constant=None,repair=False):
        self.evaluations=0
        self.seen=[]
        self.constant=constant
        self.repair=repair
        self.last_effective_genes=None
    def __call__(self,genes):
        self.evaluations+=1
        self.seen.append(genes.copy())
        effective=genes*0.9 if self.repair else genes.copy()
        self.last_effective_genes=effective
        return float(np.sum((effective-0.2)**2)) if self.constant is None else self.constant


@pytest.mark.parametrize('cls',CLASSES)
@pytest.mark.parametrize('budget',[0,1,2,7,41,83])
def test_budgets_history_determinism(cls,budget):
    runs=[]
    for _ in range(2):
        fitness=Quadratic()
        callbacks=[]
        optimiser=cls(fitness,6,budget,42,progress_callback=lambda *entry: callbacks.append(entry))
        genes,value=optimiser.optimise()
        assert fitness.evaluations==budget
        assert optimiser.budget_left()==0
        assert optimiser.history==callbacks
        assert [entry[0] for entry in optimiser.history]==list(range(1,budget+1))
        assert all(a[1]>=b[1] for a,b in zip(optimiser.history,optimiser.history[1:]))
        if budget:
            assert np.isfinite(genes).all() and np.all(abs(genes)<=1)
            np.testing.assert_array_equal(fitness.seen[0],np.zeros(6))
            assert Quadratic()(genes)==value
        else:
            assert genes is None and np.isinf(value)
        runs.append((genes,value,optimiser.history))
    np.testing.assert_array_equal(runs[0][0],runs[1][0])
    assert runs[0][1:]==runs[1][1:]


@pytest.mark.parametrize('cls',CLASSES)
def test_stop_events_and_infinite_objectives(cls):
    stop=threading.Event()
    stop.set()
    fitness=Quadratic()
    optimiser=cls(fitness,6,100,42,stop_event=stop)
    assert optimiser.optimise()==(None,float('inf'))
    assert fitness.evaluations==0
    stop.clear()
    optimiser.progress_callback=lambda *args: stop.set()
    optimiser.optimise()
    assert fitness.evaluations==1
    fitness=Quadratic(constant=float('inf'))
    optimiser=cls(fitness,6,80,42)
    genes,value=optimiser.optimise()
    assert fitness.evaluations==80 and np.isinf(value)
    assert np.isfinite(genes).all()


@pytest.mark.parametrize('cls',CLASSES)
def test_effective_genes_follow_each_evaluation(cls):
    # Constant replacement models an idempotent repair projection.
    fitness=Quadratic()
    def repaired(genes):
        fitness.evaluations+=1
        fitness.last_effective_genes=np.full(6,0.2)
        return 0.0
    class RepairFitness:
        @property
        def evaluations(self): return fitness.evaluations
        @property
        def last_effective_genes(self): return fitness.last_effective_genes
        def __call__(self,genes): return repaired(genes)
    optimiser=cls(RepairFitness(),6,80,42)
    genes,value=optimiser.optimise()
    np.testing.assert_array_equal(genes,np.full(6,0.2))
    assert value==0
    if cls is GeneticAlgorithm:
        for individual in optimiser.population:
            np.testing.assert_array_equal(individual,np.full(6,0.2))
    else:
        np.testing.assert_array_equal(optimiser.current_genes,np.full(6,0.2))


@pytest.mark.parametrize('cls',CLASSES)
def test_actual_repair_return_consistency(cls):
    track=create_circle_track(n_points=180,n_control_points=6)
    vehicle=VehicleModel()
    fitness=Fitness(track,vehicle,'repair',smoothness_weight=0)
    optimiser=cls(fitness,6,80,42)
    # Force an overshooting candidate through the shared evaluation entry point.
    candidate=np.ones(6)
    candidate[0]=-1
    optimiser.evaluate(candidate)
    assert fitness.last_result.repairs>0
    genes,value=optimiser.optimise()
    fresh=Fitness(track,vehicle,'repair',smoothness_weight=0)
    assert fresh(genes)==value
    assert fresh.last_result.valid
    assert track.violations(track.path_from_offsets(genes))==0
    assert fitness.evaluations==80


def test_hill_restart_and_strict_acceptance():
    fitness=Quadratic(constant=1.0)
    optimiser=HillClimbing(fitness,6,10,42,config={'stagnation_threshold':2})
    genes,value=optimiser.optimise()
    assert optimiser.restarts==3
    assert optimiser.accepted_values==[]
    np.testing.assert_array_equal(genes,np.zeros(6))
    fitness=Quadratic()
    optimiser=HillClimbing(fitness,6,100,42)
    optimiser.optimise()
    assert all(a[1]>b[1] for a,b in zip(optimiser.accepted_values,optimiser.accepted_values[1:]))


def test_annealing_calibration_cooling_and_acceptance():
    assert SimulatedAnnealing.acceptance_probability(2,1,1)==1
    assert SimulatedAnnealing.acceptance_probability(1,2,1)==pytest.approx(np.exp(-1))
    assert SimulatedAnnealing.acceptance_probability(np.inf,1,1)==1
    assert SimulatedAnnealing.acceptance_probability(1,np.inf,1)==0
    fitness=Quadratic()
    optimiser=SimulatedAnnealing(fitness,6,180,42,config={"initial_acceptance":0.8,"final_temperature_ratio":0.001})
    genes,value=optimiser.optimise()
    assert optimiser.calibration_evaluations==50
    assert len(optimiser.temperatures)==129
    assert np.all(np.diff(optimiser.temperatures)<=0)
    assert optimiser.temperatures[-1]/optimiser.temperatures[0]==pytest.approx(0.001)
    assert np.isfinite(optimiser.initial_temperature) and optimiser.initial_temperature>0
    assert value<=optimiser.current_value
    # Reconstruct the positive calibration deltas from recorded evaluated neighbours.
    fitness=Quadratic()
    optimiser=SimulatedAnnealing(fitness,6,110,42,config={"initial_acceptance":0.8,"final_temperature_ratio":0.001})
    optimiser.optimise()
    start=fitness.seen[0]
    start_value=np.sum((start-0.2)**2)
    deltas=[np.sum((g-0.2)**2)-start_value for g in fitness.seen[1:51]]
    expected=-np.mean([d for d in deltas if d>0])/np.log(0.8)
    assert optimiser.initial_temperature==pytest.approx(expected)


@pytest.mark.parametrize('selection',['tournament','roulette'])
@pytest.mark.parametrize('crossover',['uniform','blend'])
@pytest.mark.parametrize('elitism',[0,2])
def test_ga_operator_combinations(selection,crossover,elitism):
    fitness=Quadratic()
    optimiser=GeneticAlgorithm(fitness,6,91,42,config={'selection':selection,'crossover':crossover,'elitism':elitism})
    genes,value=optimiser.optimise()
    assert fitness.evaluations==91
    assert value==min(np.sum((g-0.2)**2) for g in fitness.seen)
    assert value==Quadratic()(genes)
    assert len(optimiser.population)<=40


def test_ga_selection_crossover_mutation_and_elites():
    ga=GeneticAlgorithm(Quadratic(),6,100,42,config={'population_size':3,'tournament_size':3,'elitism':2,'mutation_sigma':0.15,'minimum_mutation_sigma':0.02,'decreasing_mutation':True})
    assert ga.select_index([3,1,2])==1
    ga.config['selection']='roulette'
    draws=[ga.select_index([1,2,np.inf]) for _ in range(3000)]
    assert draws.count(0)>draws.count(1)>draws.count(2)
    assert all(0<=ga.select_index([np.inf]*3)<3 for _ in range(10))
    ga.config['crossover_rate']=1
    ga.config['crossover']='uniform'
    assert set(ga.crossover(np.ones(6),-np.ones(6))) <= {-1,1}
    ga.config['crossover']='blend'
    child=ga.crossover(np.full(6,0.1),np.full(6,0.2))
    assert np.all(child>=0.07) and np.all(child<=0.23)
    ga.config['mutation_rate']=1
    assert np.all(abs(ga.mutate(np.ones(6),0))<=1)
    assert ga.mutation_sigma(0)==0.15
    assert ga.mutation_sigma(10000)==0.02
    ga.config['decreasing_mutation']=False
    assert ga.mutation_sigma(10000)==0.15
    fitness=Quadratic()
    ga=GeneticAlgorithm(fitness,6,5,42,config={'population_size':4,'elitism':2})
    ga.optimise()
    assert len(ga.population)==3
    assert fitness.evaluations==5
    assert min(ga.values)==ga.best_value


@pytest.mark.parametrize('cls,config',[
    (HillClimbing,{'neighbour_sigma':-1}), (HillClimbing,{'stagnation_threshold':0}),
    (SimulatedAnnealing,{'final_temperature_ratio':0}), (SimulatedAnnealing,{'initial_acceptance':1}),
    (GeneticAlgorithm,{'population_size':0}), (GeneticAlgorithm,{'mutation_rate':2}),
    (GeneticAlgorithm,{'crossover_rate':-0.1}), (GeneticAlgorithm,{'tournament_size':41}),
    (GeneticAlgorithm,{'elitism':-1}), (GeneticAlgorithm,{'elitism':41}),
    (GeneticAlgorithm,{'elitism':40}), (GeneticAlgorithm,{'selection':'bad'}),
    (GeneticAlgorithm,{'crossover':'bad'}), (GeneticAlgorithm,{'mutation_sigma':-1}),
    (GeneticAlgorithm,{'decreasing_mutation':1}), (HillClimbing,{'unknown':1}),
])
def test_invalid_configs(cls,config):
    with pytest.raises(ValueError):
        cls(Quadratic(),6,10,42,config=config)


def test_base_validation_and_reuse():
    for budget in [-1,0.5,True]:
        with pytest.raises(ValueError):
            HillClimbing(Quadratic(),6,budget,42)
    fitness=Quadratic()
    fitness(np.zeros(6))
    with pytest.raises(ValueError,match='fresh'):
        HillClimbing(fitness,6,10,42)
    optimiser=HillClimbing(Quadratic(),6,2,42)
    with pytest.raises(ValueError):
        optimiser.evaluate(np.full(6,np.nan))
    optimiser.evaluate(np.full(6,3))
    np.testing.assert_array_equal(optimiser.last_effective_genes,np.ones(6))
    optimiser.evaluate(np.zeros(6))
    with pytest.raises(RuntimeError):
        optimiser.evaluate(np.zeros(6))


@pytest.mark.parametrize('cls', CLASSES)
def test_stop_arriving_between_loop_check_and_evaluation(cls):
    class ArrivingStop:
        def __init__(self):
            self.checks = 0
        def is_set(self):
            self.checks += 1
            return self.checks >= 2
    fitness = Quadratic()
    optimiser = cls(fitness, 6, 10, 42, stop_event=ArrivingStop())
    assert optimiser.optimise() == (None, float('inf'))
    assert fitness.evaluations == 0
