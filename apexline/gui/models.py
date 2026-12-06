"""Validated requests and simulation results shared by GUI workers and tests."""
from dataclasses import dataclass
import numpy as np
from apexline.configuration import number
from apexline.data_loader import ROOT
from experiments.experiment_config import METHODS, current_snapshot
from experiments.experiment_runner import objects_for, finite_or_none
from apexline.gui.lap_animator import LapTrajectory

LABELS = {'centreline':'Centreline', 'genetic':'Genetic Algorithm',
          'hill_climbing':'Hill Climbing', 'annealing':'Simulated Annealing', 'all':'Compare All'}


def available_tracks():
    return sorted(p.stem for p in (ROOT/'data/processed').glob('*.csv'))


@dataclass(frozen=True)
class RunRequest:
    track: str = 'spielberg'
    method: str = 'centreline'
    budget: int = 3000
    seed: int = 0
    n_control_points: int = 24
    constraint_mode: str = 'penalty'

    def __post_init__(self):
        if self.track not in available_tracks():
            raise ValueError('Select an available processed track. Run python -m apexline.prepare_tracks if data is missing.')
        if self.method not in LABELS:
            raise ValueError('Select a supported algorithm.')
        number('Evaluation budget',self.budget,1,integer=True)
        number('Seed',self.seed,0,integer=True)
        number('Control points',self.n_control_points,3,integer=True)
        if self.constraint_mode not in ('reject','penalty','repair'):
            raise ValueError('Constraint mode must be reject, penalty or repair.')

    @property
    def methods(self):
        return list(METHODS) if self.method=='all' else ([] if self.method=='centreline' else [self.method])

    def spec(self, method, snapshot=None):
        snapshot = snapshot or current_snapshot()
        return {'track':self.track,'method':method,'budget':self.budget,'seed':self.seed,
                'n_control_points':self.n_control_points,'constraint_mode':self.constraint_mode,
                'snapshot':snapshot,'algorithm_config':snapshot['algorithms'].get(method,{})}


@dataclass
class GuiResult:
    spec: dict
    row: dict
    genes: np.ndarray
    history: np.ndarray
    track: object
    path: object
    trajectory: object

    @property
    def method(self):
        return self.spec['method']


def build_result(spec, genes, history=(), evaluations=0, runtime=0., status='completed'):
    track,vehicle,fitness = objects_for(spec)
    genes = np.asarray(genes,dtype=float).copy()
    value = fitness(genes)
    if fitness.last_effective_genes is None or not np.array_equal(genes,fitness.last_effective_genes):
        raise ValueError('Saved genes are malformed or require additional repair.')
    result = fitness.last_result
    path = track.path_from_offsets(genes)
    trajectory = LapTrajectory.from_vehicle(path,vehicle) if result.valid else None
    baseline = vehicle.lap_time(track.path_from_offsets(np.zeros(spec['n_control_points'])))
    raw = result.lap_time if result.valid else None
    row = {key:spec[key] for key in ('track','method','budget','seed','n_control_points','constraint_mode')}
    row.update(best_lap_time=raw,best_value=finite_or_none(value),valid=result.valid,
               violation=finite_or_none(result.violation),path_length_m=path.length,evaluations=evaluations,
               runtime_s=runtime,status=status,centreline_time=baseline,
               improvement_pct=100*(baseline-raw)/baseline if result.valid else None,
               diagnostic=result.diagnostic)
    return GuiResult(spec,row,genes,np.asarray(history,dtype=float).reshape(-1,2),track,path,trajectory)


def centreline(request,snapshot=None):
    spec=request.spec('centreline',snapshot)
    spec['budget']=0
    return build_result(spec,np.zeros(request.n_control_points))
