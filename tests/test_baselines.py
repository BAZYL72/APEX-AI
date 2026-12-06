import numpy as np
import pytest
from apexline.baselines import centreline_baseline, shortest_path_baseline
from apexline.test_tracks import create_circle_track
from apexline.vehicle import VehicleModel


def test_baselines_reproducible_and_physical():
    track=create_circle_track(n_points=180,n_control_points=6)
    vehicle=VehicleModel()
    centre=centreline_baseline(track,vehicle)
    first=shortest_path_baseline(track,vehicle,maxiter=20)
    second=shortest_path_baseline(track,vehicle,maxiter=20)
    assert first==second
    assert centre['genes']==[0]*6
    assert first['path_length']<centre['path_length']
    for result in [centre,first]:
        genes=np.array(result['genes'])
        assert np.all(abs(genes)<=1)
        path=track.path_from_offsets(genes)
        assert result['valid'] and track.violations(path)==0
        assert result['lap_time']==vehicle.lap_time(path)
    assert first['geometry_calls']>0
    assert len(first['solver_runs'])==3


def test_failed_solver_recovers_with_feasible_coordinate_search(monkeypatch):
    from types import SimpleNamespace
    from apexline import baselines
    def failed_solver(objective, initial, **kwargs):
        objective(initial)
        return SimpleNamespace(x=initial.copy(), success=False, message='Simulated line-search failure', nit=0, nfev=1)
    monkeypatch.setattr(baselines, 'minimize', failed_solver)
    track = create_circle_track(n_points=120, n_control_points=3)
    result = shortest_path_baseline(track, VehicleModel())
    assert result['all_searches_resolved'] and result['valid']
    assert result['path_length'] < centreline_baseline(track, VehicleModel())['path_length']
    for run in result['solver_runs']:
        assert not run['success']
        assert run['resolved'] and run['fallback']['success']
        assert run['fallback']['final_step'] == 1e-4


def test_coordinate_sweep_limit_is_reported():
    from apexline.baselines import refine_feasible_length
    track = create_circle_track(n_points=120, n_control_points=3)
    genes, status = refine_feasible_length(track, np.zeros(3), max_sweeps=1)
    assert not status['success']
    assert track.violations(track.path_from_offsets(genes)) == 0
    assert status['sweeps'] == 1


def test_invalid_demo_result_remains_serializable():
    import json
    from experiments.demo_phase2 import run_optimiser
    track = create_circle_track(radius=5, n_points=120)
    row, artifact = run_optimiser(track, VehicleModel(), 'hill_climbing', 2, 42, mode='reject')
    assert not row['valid']
    assert row['best_lap_time'] is None and row['best_objective'] is None
    assert artifact['history'] == [(1, None), (2, None)]
    json.dumps(artifact, allow_nan=False)
