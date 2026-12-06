import numpy as np
import pytest
from apexline import data_loader
from apexline.data_loader import COLUMNS, get_track, load_track_csv


@pytest.mark.parametrize('name', ['monza', 'spielberg', 'MONZA'])
def test_official_local_loading(name):
    frame = get_track(name)
    assert list(frame.columns) == COLUMNS
    assert np.isfinite(frame.to_numpy()).all()
    assert (frame[COLUMNS[2:]] > 0).all().all()


def test_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(data_loader, 'RAW_DIR', tmp_path)
    with pytest.raises(FileNotFoundError, match='Local track'):
        get_track('missing')


@pytest.mark.parametrize('delimiter', [',', ';'])
@pytest.mark.parametrize('header', ['comment', 'normal', 'none'])
def test_formats(tmp_path, delimiter, header):
    columns = delimiter.join(COLUMNS)
    prefix = '# metadata\n'
    if header != 'none':
        prefix += ('# ' if header == 'comment' else '') + columns + '\n'
    file = tmp_path / 'track.csv'
    file.write_text(prefix + '\n'.join(delimiter.join(row) for row in [('0','0','5','6'), ('1','0','5','6'), ('1','1','5','6')]))
    assert load_track_csv(file).shape == (3, 4)


@pytest.mark.parametrize('content,match', [
    ('# metadata', 'Empty'),
    ('x_m,y_m,w_tr_right_m\n0,0,5\n1,0,5\n1,1,5', 'Missing'),
    ('0,0,5,5\n1,0,5\n1,1,5,5', 'Malformed'),
    ('x_m,y_m,w_tr_right_m,w_tr_left_m\n0,0,5,5\nwrong,0,5,5\n1,1,5,5', 'numeric'),
    ('0,0,5,5\n1,nan,5,5\n1,1,5,5', 'NaN'),
    ('0,0,5,5\n1,inf,5,5\n1,1,5,5', 'infinite'),
    ('0,0,5,5\n1,0,0,5\n1,1,5,5', 'positive'),
    ('0,0,5,5\n0,0,5,5\n1,1,5,5', 'Duplicate'),
])
def test_invalid_csv(tmp_path, content, match):
    file = tmp_path / 'bad.csv'
    file.write_text(content)
    with pytest.raises(ValueError, match=match):
        load_track_csv(file)
