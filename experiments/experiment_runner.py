"""Spawn-safe experiments with verified resumable per-run artifacts."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import json
import multiprocessing
import os
import shutil
import tempfile
import time
import traceback
from zipfile import BadZipFile
from apexline.configuration import number
import numpy as np
import pandas as pd
from apexline.baselines import load_processed_track
from apexline.data_loader import ROOT
from experiments.experiment_config import (METHODS, EXPERIMENTS, OPERATORS, digest, file_hash,
                               read_experiment_config, load_snapshot, validate_snapshot)
from apexline.fitness import Fitness
from apexline.test_tracks import create_circle_track
from apexline.vehicle import VehicleModel

REQUIRED_COLUMNS = ['track', 'method', 'variant', 'seed', 'best_lap_time', 'best_value',
                    'evaluations', 'runtime_s', 'valid']
IDENTITY_FIELDS = ['experiment', 'track', 'method', 'variant', 'seed', 'budget',
                   'n_control_points', 'constraint_mode', 'config_hash']


def atomic_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_json(path, value):
    atomic_bytes(path, json.dumps(value, indent=2, sort_keys=True, allow_nan=False).encode())


@contextmanager
def writer_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / '.writer.lock').open('a+b') as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Another experiment writer owns this output directory.') from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def objects_for(spec):
    vehicle = VehicleModel(spec['snapshot']['vehicle'])
    track = (create_circle_track(n_points=180, n_control_points=spec['n_control_points'])
             if spec['track'] == 'circle' else
             load_processed_track(spec['track'], vehicle, spec['n_control_points']))
    fitness = Fitness(track, vehicle, spec['constraint_mode'],
                      penalty_weight=spec['snapshot']['penalty_weight'])
    return track, vehicle, fitness


def finite_or_none(value):
    return float(value) if value is not None and np.isfinite(value) else None


def execute_run(spec):
    """Worker entry point. Only the parent process writes persistent output."""
    validate_snapshot(spec['snapshot'])
    track, vehicle, fitness = objects_for(spec)
    baseline = vehicle.lap_time(track.path_from_offsets(np.zeros(spec['n_control_points'])))
    optimiser = METHODS[spec['method']](fitness, spec['n_control_points'], spec['budget'], spec['seed'],
                                        config=spec['algorithm_config'])
    started = time.perf_counter()
    genes, value = optimiser.optimise()
    runtime = time.perf_counter() - started
    verifier = Fitness(track, vehicle, spec['constraint_mode'], penalty_weight=spec['snapshot']['penalty_weight'])
    checked = verifier(genes)
    if checked != value:
        raise ValueError('Returned genes and objective disagree.')
    result = verifier.last_result
    # A repair must be idempotent for returned effective genes.
    if genes is None or not np.array_equal(verifier.last_effective_genes, genes):
        raise ValueError('Returned genes still require repair.')
    path = track.path_from_offsets(genes)
    raw_time = result.lap_time if result.valid else None
    row = {key: spec[key] for key in IDENTITY_FIELDS}
    row.update(run_id=spec['run_id'], best_lap_time=raw_time, best_value=finite_or_none(value),
               evaluations=fitness.evaluations, runtime_s=runtime, valid=result.valid,
               violation=finite_or_none(result.violation), path_length_m=path.length,
               centreline_time=baseline, improvement_pct=100 * (baseline - raw_time) / baseline if result.valid else None,
               verification_evaluations=1, status='completed', diagnostic=result.diagnostic)
    return {'row': row, 'genes': genes, 'history': np.asarray(optimiser.history, dtype=float)}


def same_number(actual, expected):
    if actual is None or expected is None:
        return actual is None and expected is None
    return bool(np.isclose(actual, expected, rtol=1e-10, atol=1e-9))


def validate_payload(spec, row, genes, history, reconstruct=True):
    if not set(REQUIRED_COLUMNS + IDENTITY_FIELDS + ['run_id', 'status']).issubset(row):
        raise ValueError('Missing result columns.')
    if row['run_id'] != spec['run_id'] or any(row[key] != spec[key] for key in IDENTITY_FIELDS):
        raise ValueError('Result identity does not match its requested combination.')
    if row['status'] != 'completed' or row['evaluations'] != spec['budget']:
        raise ValueError('Result is incomplete or has an incorrect evaluation count.')
    if not isinstance(row['valid'], bool) or not np.isfinite(row['runtime_s']) or row['runtime_s'] < 0:
        raise ValueError('Invalid validity flag or runtime.')
    if genes.shape != (spec['n_control_points'],) or not np.isfinite(genes).all() or np.any(abs(genes) > 1):
        raise ValueError('Malformed saved genes.')
    if history.shape != (spec['budget'], 2) or not np.array_equal(history[:, 0], np.arange(1, spec['budget'] + 1)):
        raise ValueError('Invalid history evaluation counts.')
    values = history[:, 1]
    if np.isnan(values).any() or np.isneginf(values).any() or np.any(values[1:] > values[:-1]):
        raise ValueError('History must contain nonincreasing best-so-far objectives.')
    expected = float('inf') if row['best_value'] is None else row['best_value']
    if values[-1] != expected:
        raise ValueError('Final history value disagrees with result.')
    if row['valid']:
        if row['best_lap_time'] is None or not np.isfinite(row['best_lap_time']) or row['best_lap_time'] <= 0:
            raise ValueError('Valid result requires a finite positive lap time.')
    elif row['best_lap_time'] is not None or row['improvement_pct'] is not None:
        raise ValueError('Invalid results must not report a valid lap time or improvement.')
    if reconstruct:
        track, vehicle, verifier = objects_for(spec)
        checked = verifier(genes)
        result = verifier.last_result
        if not same_number(finite_or_none(checked), row['best_value']) or result.valid != row['valid']:
            raise ValueError('Saved genes fail objective or validity reconstruction.')
        if not np.array_equal(genes, verifier.last_effective_genes):
            raise ValueError('Saved genes are not the effective repaired genes.')
        path = track.path_from_offsets(genes)
        baseline = vehicle.lap_time(track.path_from_offsets(np.zeros(spec['n_control_points'])))
        raw = result.lap_time if result.valid else None
        improvement = 100 * (baseline - raw) / baseline if result.valid else None
        checks = [(raw, row['best_lap_time']), (path.length, row['path_length_m']),
                  (finite_or_none(result.violation), row['violation']), (baseline, row['centreline_time']),
                  (improvement, row['improvement_pct'])]
        if not all(same_number(a, b) for a, b in checks):
            raise ValueError('Saved metrics fail reconstruction.')


class ExperimentRunner:
    def __init__(self, config):
        self.config = read_experiment_config(config)
        self.snapshot = load_snapshot(self.config)
        output = Path(self.config['output_dir'])
        self.output = output if output.is_absolute() else ROOT / output
        self.failed = []
        self.completed_now = 0
        self.resumed = 0

    def make_spec(self, experiment, track, method, variant, seed, *, mode=None, n=None, settings=None, budget=None):
        if experiment not in EXPERIMENTS + ('tuning', 'benchmark', 'smoke'):
            raise ValueError('Unknown experiment.')
        if track not in ('spielberg', 'monza', 'circle') or method not in METHODS:
            raise ValueError('Unknown track or method.')
        if experiment == 'main_comparison' and variant != 'baseline':
            raise ValueError('Unknown main-comparison variant.')
        if experiment == 'constraints' and variant not in ('reject', 'penalty', 'repair'):
            raise ValueError('Unknown constraint variant.')
        if experiment == 'ga_operators' and variant not in OPERATORS:
            raise ValueError('Unknown GA operator variant.')
        budget = self.config['budget'] if budget is None else budget
        n = self.config['n_control_points'] if n is None else n
        number('budget', budget, 1, integer=True)
        number('n_control_points', n, 3, integer=True)
        number('seed', seed, 0, integer=True)
        if mode is not None and mode not in ('reject', 'penalty', 'repair'):
            raise ValueError('Unknown constraint mode.')
        algorithm = deepcopy(self.snapshot['algorithms'][method])
        if settings:
            algorithm.update(settings)
        class EmptyFitness:
            evaluations = 0
        METHODS[method](EmptyFitness(), n or self.config['n_control_points'], budget or self.config['budget'], seed, config=algorithm)
        spec = {'experiment': experiment, 'track': track, 'method': method, 'variant': variant,
                'seed': seed, 'budget': budget or self.config['budget'], 'n_control_points': n or self.config['n_control_points'],
                'constraint_mode': mode or self.config['constraint_mode'], 'algorithm_config': algorithm,
                'snapshot': self.snapshot}
        spec['config_hash'] = digest({'snapshot': self.snapshot, 'algorithm_config': algorithm})
        spec['run_id'] = digest(spec)
        return spec

    def combinations(self, experiment):
        specs = []
        for seed in self.config['final_seeds']:
            if experiment == 'main_comparison':
                for track in self.config['tracks']:
                    for method in self.config['methods']:
                        specs.append(self.make_spec(experiment, track, method, 'baseline', seed))
            elif experiment == 'constraints':
                for mode in ('reject', 'penalty', 'repair'):
                    specs.append(self.make_spec(experiment, 'spielberg', 'genetic', mode, seed, mode=mode))
            elif experiment == 'ga_operators':
                for variant, changes in OPERATORS.items():
                    settings = {'selection': 'tournament', 'crossover': 'blend', 'decreasing_mutation': True, 'elitism': 2, **changes}
                    specs.append(self.make_spec(experiment, 'spielberg', 'genetic', variant, seed, settings=settings))
            elif experiment == 'control_points':
                for n in (15, 25, 40):
                    specs.append(self.make_spec(experiment, 'spielberg', 'genetic', f'n{n}', seed, n=n))
            else:
                raise ValueError('Unknown experiment.')
        return specs

    def paths(self, spec):
        stem = spec['run_id']
        return (self.output / 'runs' / f'{stem}.json', self.output / 'histories' / f'{stem}.npz',
                self.output / 'genes' / f'{stem}.npz')

    def read_completed(self, spec):
        record_path, history_path, genes_path = self.paths(spec)
        record = json.loads(record_path.read_text(encoding='utf-8'))
        if record['spec'] != spec:
            raise ValueError('Stored specification differs from requested run.')
        if record['history_sha256'] != file_hash(history_path) or record['genes_sha256'] != file_hash(genes_path):
            raise ValueError('Artifact checksum mismatch.')
        with np.load(history_path, allow_pickle=False) as stored:
            if stored['run_id'].item() != spec['run_id'] or stored['config_hash'].item() != spec['config_hash']:
                raise ValueError('History metadata mismatch.')
            history = np.column_stack([stored['evaluations'], stored['best_so_far']])
        with np.load(genes_path, allow_pickle=False) as stored:
            if stored['run_id'].item() != spec['run_id'] or stored['config_hash'].item() != spec['config_hash']:
                raise ValueError('Gene metadata mismatch.')
            genes = stored['genes']
        validate_payload(spec, record['row'], genes, history)
        return record['row']

    def persist(self, spec, payload):
        validate_payload(spec, payload['row'], payload['genes'], payload['history'])
        record_path, history_path, genes_path = self.paths(spec)
        history_buffer, genes_buffer = BytesIO(), BytesIO()
        metadata = {'run_id': spec['run_id'], 'config_hash': spec['config_hash']}
        np.savez_compressed(history_buffer, evaluations=payload['history'][:, 0].astype(int),
                            best_so_far=payload['history'][:, 1], **metadata)
        np.savez_compressed(genes_buffer, genes=payload['genes'], **metadata)
        atomic_bytes(history_path, history_buffer.getvalue())
        atomic_bytes(genes_path, genes_buffer.getvalue())
        record = {'spec': spec, 'row': payload['row'], 'history_sha256': file_hash(history_path), 'genes_sha256': file_hash(genes_path)}
        atomic_json(record_path, record)

    def export(self, experiment, rows, expected_ids):
        path = self.output / f'{experiment}.csv'
        if path.exists():
            try:
                previous = pd.read_csv(path)
                archive_needed = 'run_id' not in previous or not set(previous.run_id).issubset(expected_ids)
            except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError):
                archive_needed = True
            if archive_needed:
                archive = self.output / 'archives' / f'{experiment}_{file_hash(path)}.csv'
                if not archive.exists():
                    atomic_bytes(archive, path.read_bytes())
        table = pd.DataFrame(rows) if rows else pd.DataFrame(columns=list(dict.fromkeys(REQUIRED_COLUMNS + IDENTITY_FIELDS + ['run_id', 'status'])))
        if not table.empty:
            table = table.sort_values(['track', 'method', 'variant', 'seed', 'run_id']).reset_index(drop=True)
            leading = REQUIRED_COLUMNS + [c for c in table if c not in REQUIRED_COLUMNS]
            table = table[leading]
        atomic_bytes(path, table.to_csv(index=False).encode())
        return table

    def run_jobs(self, specs, *, resume=True, progress=True):
        if not specs or len({spec['run_id'] for spec in specs}) != len(specs):
            raise ValueError('Jobs must be nonempty and unique.')
        experiment = specs[0]['experiment']
        if any(spec['experiment'] != experiment for spec in specs):
            raise ValueError('A batch must contain one experiment.')
        rows, pending = [], []
        ids = {spec['run_id'] for spec in specs}
        self.failed, self.completed_now, self.resumed = [], 0, 0
        with writer_lock(self.output):
            for spec in specs:
                files = self.paths(spec)
                if files[0].exists():
                    try:
                        row = self.read_completed(spec)
                    except (ValueError, KeyError, OSError, EOFError, TypeError, BadZipFile) as exc:
                        quarantine = self.output / 'quarantine' / f'{spec["run_id"]}_{time.time_ns()}'
                        quarantine.mkdir(parents=True)
                        for file in files:
                            if file.exists():
                                shutil.copy2(file, quarantine / file.name)
                        atomic_json(quarantine / 'reason.json', {'reason': str(exc)})
                    else:
                        if not resume:
                            raise FileExistsError('Verified results already exist; use --resume to retain them.')
                        rows.append(row)
                        self.resumed += 1
                        continue
                pending.append(spec)
            self.export(experiment, rows, ids)

            def completed(spec, payload=None, error=None):
                if error is not None:
                    failure = {'run_id': spec['run_id'], 'spec': spec, 'error': str(error), 'traceback': traceback.format_exc()}
                    self.failed.append(failure)
                    atomic_json(self.output / 'failures' / f'{spec["run_id"]}_{time.time_ns()}.json', failure)
                else:
                    self.persist(spec, payload)
                    rows.append(payload['row'])
                    self.completed_now += 1
                    self.export(experiment, rows, ids)
                if progress:
                    print(f'{experiment}: {len(rows)}/{len(specs)} complete; {len(self.failed)} failed', flush=True)

            if self.config['parallel_workers'] == 1:
                for spec in pending:
                    try:
                        completed(spec, execute_run(spec))
                    except Exception as exc:
                        completed(spec, error=exc)
            else:
                context = multiprocessing.get_context('spawn')
                with ProcessPoolExecutor(max_workers=self.config['parallel_workers'], mp_context=context) as pool:
                    futures = {pool.submit(execute_run, spec): spec for spec in pending}
                    for future in as_completed(futures):
                        spec = futures[future]
                        try:
                            completed(spec, future.result())
                        except Exception as exc:
                            completed(spec, error=exc)
            return self.export(experiment, rows, ids)

    def run_experiment(self, experiment, *, resume=True, progress=True):
        return self.run_jobs(self.combinations(experiment), resume=resume, progress=progress)

    def run_all(self, *, resume=True):
        results = {}
        for experiment in EXPERIMENTS:
            if self.config['experiments'][experiment]:
                results[experiment] = self.run_experiment(experiment, resume=resume)
                if self.failed:
                    raise RuntimeError(f'{experiment} has failed runs; saved results can be resumed.')
        return results

    def validate_experiment(self, experiment, *, full=False):
        specs = self.combinations(experiment)
        if full:
            if self.config['final_seeds'] != list(range(20)) or self.config['n_control_points'] != 24:
                raise ValueError('Mandatory experiments require seeds 0..19 and 24 controls.')
            if set(self.config['tracks']) != {'spielberg', 'monza'} or set(self.config['methods']) != set(METHODS):
                raise ValueError('Mandatory experiment track or method matrix is incomplete.')
        table = pd.read_csv(self.output / f'{experiment}.csv')
        expected = {spec['run_id'] for spec in specs}
        if 'run_id' not in table or table.run_id.duplicated().any() or set(table.run_id) != expected:
            raise ValueError('Result combinations are missing, duplicated, or unexpected.')
        indexed = table.set_index('run_id')
        for spec in specs:
            row = self.read_completed(spec)
            exported = indexed.loc[spec['run_id']]
            for key, value in row.items():
                if key == 'run_id':
                    continue
                actual = exported[key]
                if value is None:
                    if not pd.isna(actual):
                        raise ValueError(f'CSV metric mismatch: {key}')
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    if not same_number(float(actual), value):
                        raise ValueError(f'CSV metric mismatch: {key}')
                elif str(actual) != str(value) and not (value == '' and pd.isna(actual)):
                    raise ValueError(f'CSV metadata mismatch: {key}')
        return table
