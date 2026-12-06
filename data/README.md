# Track data

The workspace contains the supplied TUM-format raw files `data/raw/Monza.csv` and `data/raw/Spielberg.csv`. Each has the commented header `x_m,y_m,w_tr_right_m,w_tr_left_m`, followed by comma-separated numeric rows. Coordinates and per-side widths are in metres.

Both supplied files match the upstream TUMFTM Racetrack Database byte-for-byte according to their Git blob SHA-1 identifiers, verified against GitHub directory metadata on 15 November 2026. The repository identifies its licence as LGPL version 3. The metadata verification record, local SHA-256 hashes, source URLs, and matching blob identifiers are stored in `data/provenance.json`. [Upstream repository](https://github.com/TUMFTM/racetrack-database) and [licence](https://github.com/TUMFTM/racetrack-database/blob/master/LICENSE).

The original download date was absent from the supplied project and cannot be reconstructed from the available records. The verification date records this comparison. The upstream README describes centreline coordinates originating from OpenStreetMap, followed by smoothing, with track widths extracted from satellite imagery. [Upstream processing description](https://github.com/TUMFTM/racetrack-database#data-source-and-processing).

| File | Verified upstream source | Git blob SHA-1 |
|---|---|---|
| Monza.csv | [Monza source](https://github.com/TUMFTM/racetrack-database/blob/master/tracks/Monza.csv) | 6d32bc7bb35d5fc8e85222dd499af11442562f82 |
| Spielberg.csv | [Spielberg source](https://github.com/TUMFTM/racetrack-database/blob/master/tracks/Spielberg.csv) | 2142560d8be62ef4cb2c358d182f866a283f3529 |

The loader reads local files and validates numeric values, positive widths, row lengths, and ordered consecutive geometry. Consecutive duplicates raise an error. Preprocessing accepts a single duplicated closing point only when its widths agree with the first point, and removes that closing copy from the output representation. No other geometry is discarded.

Run `python -m apexline.prepare_tracks` to generate lowercase CSV filenames under `data/processed/`. Columns are `s_m,x_m,y_m,w_tr_right_m,w_tr_left_m`. The sampling grid covers the raw closed polyline at uniform arc-length intervals of at most the requested spacing. `s_m` measures distance on that source polyline. Chord distances on the resampled geometry differ slightly and are recomputed by `Track`. Widths receive a three-sample periodic average.

The input SHA-256 values recorded before implementation and verified afterward are below.

| File | SHA-256 |
|---|---|
| Monza.csv | 4B5993986E67950DF1B89EFA03A4DF02127F07B7213985917F0BAD27AD3D48B6 |
| Spielberg.csv | 277B2854C4323021B10B6B63EBFE6A6CC971F494C0728202E910D67D7D65DC8C |
