"""Validated experiment matrices and immutable numerical configuration snapshots."""
from copy import deepcopy
from pathlib import Path
import hashlib
import importlib.metadata
import json
import platform
import sys
import yaml
from apexline.configuration import load_config, number
from apexline.data_loader import ROOT
from apexline.optimisers import GeneticAlgorithm, HillClimbing, SimulatedAnnealing
from apexline.vehicle import VehicleModel

METHODS = {'genetic': GeneticAlgorithm, 'hill_climbing': HillClimbing, 'annealing': SimulatedAnnealing}
CONFIG_NAMES = {'genetic': 'ga', 'hill_climbing': 'hill_climbing', 'annealing': 'annealing'}
EXPERIMENTS = ('main_comparison', 'constraints', 'ga_operators', 'control_points')
OPERATORS = {'baseline': {}, 'roulette': {'selection': 'roulette'},
             'uniform': {'crossover': 'uniform'}, 'fixed_mutation': {'decreasing_mutation': False},
             'no_elitism': {'elitism': 0}}
CORE_FILES = [
    'apexline/track.py', 'apexline/vehicle.py', 'apexline/fitness.py', 'apexline/constraints.py',
    'apexline/configuration.py', 'apexline/baselines.py', 'apexline/data_loader.py', 'apexline/test_tracks.py',
    'experiments/experiment_config.py', 'experiments/experiment_runner.py', 'experiments/legacy_sources.json',
]
CORE_FILES += [f'apexline/optimisers/{name}.py' for name in ('base', 'genetic', 'hill_climbing', 'annealing', '__init__')]


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f'Duplicate configuration key: {key}')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def seeds(value, label):
    if isinstance(value, dict):
        if set(value) != {'start', 'stop'}:
            raise ValueError(f'{label} requires start and stop.')
        for key in value:
            number(f'{label}.{key}', value[key], 0, integer=True)
        if value['stop'] < value['start']:
            raise ValueError(f'{label} range is reversed.')
        value = list(range(value['start'], value['stop'] + 1))
    if not isinstance(value, list) or not value:
        raise ValueError(f'{label} must be a nonempty seed list.')
    for seed in value:
        number(label, seed, 0, integer=True)
    if len(set(value)) != len(value):
        raise ValueError(f'{label} contains duplicates.')
    return value


def read_experiment_config(source):
    if isinstance(source, dict):
        config = deepcopy(source)
    else:
        with Path(source).open(encoding='utf-8-sig') as stream:
            config = yaml.load(stream, Loader=UniqueLoader)
    required = {'tracks', 'methods', 'n_control_points', 'budget', 'final_seeds',
                'development_seeds', 'constraint_mode', 'output_dir', 'parallel_workers', 'experiments'}
    if not isinstance(config, dict) or required - set(config):
        raise ValueError('Missing required experiment configuration fields.')
    if set(config) - required - {'frozen_config'}:
        raise ValueError('Unknown experiment configuration fields.')
    for key, allowed in [('tracks', {'spielberg', 'monza', 'circle'}), ('methods', set(METHODS))]:
        values = config[key]
        if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values):
            raise ValueError(f'{key} must be a nonempty list of names.')
        if len(set(values)) != len(values) or set(values) - allowed:
            raise ValueError(f'Invalid or duplicate {key}.')
    number('budget', config['budget'], 1, integer=True)
    number('n_control_points', config['n_control_points'], 3, integer=True)
    number('parallel_workers', config['parallel_workers'], 1, integer=True)
    config['final_seeds'] = seeds(config['final_seeds'], 'final_seeds')
    config['development_seeds'] = seeds(config['development_seeds'], 'development_seeds')
    if set(config['final_seeds']) & set(config['development_seeds']):
        raise ValueError('Development and final seeds must be disjoint.')
    if config['constraint_mode'] not in ('reject', 'penalty', 'repair'):
        raise ValueError('Unknown constraint mode.')
    enabled = config['experiments']
    if not isinstance(enabled, dict) or set(enabled) != set(EXPERIMENTS) or not all(isinstance(v, bool) for v in enabled.values()):
        raise ValueError('experiments must define each supported experiment exactly once with boolean flags.')
    if not isinstance(config['output_dir'], str) or not config['output_dir'].strip():
        raise ValueError('output_dir must be a nonempty path.')
    return config


def current_snapshot():
    return {'algorithms': {method: load_config(name) for method, name in CONFIG_NAMES.items()},
            'vehicle': load_config('vehicle'), 'penalty_weight': load_config('fitness')['penalty_weight'],
            'source_hashes': {name: file_hash(ROOT / name) for name in CORE_FILES},
            'data_hashes': {name: file_hash(ROOT / 'data/processed' / f'{name}.csv') for name in ('spielberg', 'monza')},
            'environment': {'python': sys.version, 'platform': platform.platform(),
                            'versions': {name: importlib.metadata.version(name) for name in ('numpy', 'scipy', 'pandas', 'PyYAML')}}}


def validate_snapshot(snapshot):
    if snapshot['environment']['python'] != sys.version or any(
            importlib.metadata.version(name) != version
            for name, version in snapshot['environment']['versions'].items()):
        raise ValueError('Frozen numerical environment mismatch.')
    VehicleModel(snapshot['vehicle'])
    class EmptyFitness:
        evaluations = 0
    for method, settings in snapshot['algorithms'].items():
        METHODS[method](EmptyFitness(), 24, 1, 100, config=settings)
    number('penalty_weight', snapshot['penalty_weight'])
    hashes = snapshot['source_hashes']
    if 'track.py' in hashes:
        # Pre-layout records identify the original paths and exact file bytes.
        relocation = json.loads((ROOT / 'experiments/legacy_sources.json').read_text())
        if set(hashes) != set(relocation):
            raise ValueError('Incomplete legacy source fingerprint.')
        for name, expected in hashes.items():
            entry = relocation[name]
            if expected != entry['original_sha256'] or file_hash(ROOT / entry['path']) != entry['relocated_sha256']:
                raise ValueError(f'Frozen source mismatch: {name}')
    else:
        for name, expected in hashes.items():
            if file_hash(ROOT / name) != expected:
                raise ValueError(f'Frozen source mismatch: {name}')
    for name, expected in snapshot['data_hashes'].items():
        if file_hash(ROOT / 'data/processed' / f'{name}.csv') != expected:
            raise ValueError(f'Frozen processed-data mismatch: {name}')


def load_snapshot(config):
    if config.get('frozen_config'):
        path = Path(config['frozen_config'])
        if not path.is_absolute():
            path = ROOT / path
        snapshot = json.loads(path.read_text(encoding='utf-8'))
        if snapshot.get('config_hash') != digest(snapshot['snapshot']):
            raise ValueError('Frozen snapshot fingerprint does not match its contents.')
        snapshot = snapshot['snapshot']
    else:
        snapshot = current_snapshot()
    validate_snapshot(snapshot)
    return snapshot
