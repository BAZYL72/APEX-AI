"""Shared YAML overlays and scalar validation for Phase 2 settings."""
from collections.abc import Mapping
from pathlib import Path
import numbers
import numpy as np
import yaml

CONFIG_DIR = Path(__file__).resolve().parents[1] / 'configs'


def load_config(name, overrides=None):
    with (CONFIG_DIR / f'{name}.yaml').open(encoding='utf-8-sig') as stream:
        settings = yaml.safe_load(stream)
    if overrides is not None:
        if isinstance(overrides, Mapping):
            extra = dict(overrides)
        else:
            with Path(overrides).open(encoding='utf-8-sig') as stream:
                extra = yaml.safe_load(stream)
        if not isinstance(extra, Mapping):
            raise ValueError('Configuration must be a mapping.')
        unknown = set(extra) - set(settings)
        if unknown:
            raise ValueError(f'Unknown {name} settings: {sorted(unknown)}')
        settings.update(extra)
    return settings


def number(name, value, minimum=0, maximum=None, integer=False):
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not np.isfinite(value):
        raise ValueError(f'{name} must be a finite number.')
    if integer and not isinstance(value, numbers.Integral):
        raise ValueError(f'{name} must be an integer.')
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f'{name} must be in [{minimum}, {maximum}].')
    return value
