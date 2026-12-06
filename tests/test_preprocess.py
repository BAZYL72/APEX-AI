import numpy as np
import pandas as pd
import pytest
from apexline.data_loader import COLUMNS, get_track
from apexline.preprocess import preprocess_track
from apexline.track import geometry


@pytest.mark.parametrize('name', ['monza', 'spielberg'])
def test_real_preprocessing(name):
    raw = get_track(name)
    frame = preprocess_track(raw)
    assert list(frame.columns) == ['s_m'] + COLUMNS
    assert np.isfinite(frame).all().all()
    assert frame.s_m.iloc[0] == 0
    assert np.all(np.diff(frame.s_m) > 0)
    assert np.diff(frame.s_m) == pytest.approx(5, abs=0.01)
    ds, _ = geometry(frame.x_m, frame.y_m, True)
    original, _ = geometry(raw.x_m, raw.y_m, True)
    assert np.all(ds > 0)
    assert ds[-1] == pytest.approx(5, abs=0.1)
    assert ds.sum() == pytest.approx(original.sum(), rel=0.001)
    assert (frame[COLUMNS[2:]] > 0).all().all()


def test_duplicate_closure_and_periodic_width_smoothing():
    raw = pd.DataFrame([[0,0,3,5], [10,0,6,5], [10,10,9,5], [0,10,6,5]], columns=COLUMNS)
    result = preprocess_track(raw, spacing=10)
    duplicate = pd.concat([raw, raw.iloc[:1]], ignore_index=True)
    pd.testing.assert_frame_equal(result, preprocess_track(duplicate, spacing=10))
    assert result.w_tr_right_m.to_numpy() == pytest.approx([5,6,7,6])
    assert len(result) == 4


@pytest.mark.parametrize('kwargs', [{'spacing':0}, {'spacing':np.nan}, {'smooth_window':2}, {'smooth_window':0}])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        preprocess_track(get_track('monza'), **kwargs)
