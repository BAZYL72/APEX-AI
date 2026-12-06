from io import StringIO
from pathlib import Path
import csv
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / 'data' / 'raw'
COLUMNS = ['x_m', 'y_m', 'w_tr_right_m', 'w_tr_left_m']


def validate_frame(df):
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f'Missing required columns: {sorted(missing)}')
    
    if len(df) < 3:
        raise ValueError('Track must contain at least three points')
    
    try:
        clean = df[COLUMNS].apply(pd.to_numeric, errors='raise').astype(float)

    except (ValueError, TypeError) as exc:
        raise ValueError('Track columns must be numeric') from exc
    
    if not np.isfinite(clean.to_numpy()).all():
        raise ValueError('Track contains NaN or infinite values')
    
    if (clean[COLUMNS[2:]] <= 0).any().any():
        raise ValueError('Track widths must be positive')
    
    if np.any(np.linalg.norm(np.diff(clean[COLUMNS[:2]], axis=0), axis=1) <= 1e-12):
        raise ValueError('Duplicate consecutive centreline points')
    
    return clean.reset_index(drop=True)


def load_track_csv(filename: str | Path) -> pd.DataFrame:
    lines = Path(filename).read_text(encoding='utf-8-sig').splitlines()
    
    data = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith('#')]
    if not data:
        raise ValueError(f'Empty track file: {filename}')
    delimiter = ';' if ';' in data[0] else ','
    first = next(csv.reader([data[0]], delimiter=delimiter))
    commented_header = None
    for line in lines:
        if line.lstrip().startswith('#'):
            candidate = next(csv.reader([line.lstrip()[1:].strip()], delimiter=delimiter))
            if 'x_m' in [item.strip() for item in candidate]:
                commented_header = [item.strip() for item in candidate]
    try:
        [float(item) for item in first]
        header = commented_header or COLUMNS
    except ValueError:
        header = [item.strip() for item in first]
        data = data[1:]
    if len(header) != len(set(header)):
        raise ValueError('Duplicate column names.')
    for number, row in enumerate(csv.reader(data, delimiter=delimiter), 1):
        if len(row) != len(header):
            raise ValueError(f'Malformed data row {number}: expected {len(header)} fields.')
    frame = pd.read_csv(StringIO('\n'.join(data)), sep=delimiter, names=header) if data else pd.DataFrame(columns=header)
    return validate_frame(frame)


def get_track(name: str) -> pd.DataFrame:
    if not isinstance(name, str) or not name or Path(name).name != name:
        raise ValueError('Track name must be a local basename.')
    matches = [p for p in RAW_DIR.glob('*.csv') if p.stem.casefold() == name.casefold()]
    if not matches:
        raise FileNotFoundError(f'Local track {name!r} missing in {RAW_DIR}')
    if len(matches) != 1:
        raise ValueError(f'Ambiguous local track name {name!r}.')
    return load_track_csv(matches[0])
