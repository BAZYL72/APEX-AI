"""Prepare local official tracks and draw normalized-normal boundaries."""
import argparse
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from apexline.data_loader import ROOT, get_track
from apexline.preprocess import preprocess_track
from apexline.track import Track
from apexline.vehicle import VehicleModel


def track_from_frame(frame, vehicle=None):
    vehicle = vehicle or VehicleModel()
    return Track(frame.x_m, frame.y_m, frame.w_tr_right_m, frame.w_tr_left_m,
                 margin_m=vehicle.margin, kappa_max=vehicle.kappa_max)


def prepare(name, spacing=5.0):
    raw = get_track(name)
    processed = preprocess_track(raw, spacing)
    track = track_from_frame(processed)
    output = ROOT / 'data' / 'processed'
    figures = ROOT / 'results' / 'figures'
    output.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    processed.to_csv(output / f'{name.lower()}.csv', index=False)
    fig, ax = plt.subplots(figsize=(9, 7))
    for label, offset in [('Centreline', np.zeros(len(track.x))), ('Left boundary', track.w_left), ('Right boundary', -track.w_right)]:
        x, y = track.x + offset * track.nx, track.y + offset * track.ny
        ax.plot(np.r_[x, x[0]], np.r_[y, y[0]], label=label, linewidth=0.9)
    ax.set(xlabel='X (m)', ylabel='Y (m)', title=f'{name.title()} track boundaries')
    ax.set_aspect('equal')
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / f'{name.lower()}_boundaries.png', dpi=200, bbox_inches='tight')
    plt.close(fig)
    path = track.path_from_offsets(np.zeros(track.n_control_points))
    widths = processed[['w_tr_right_m', 'w_tr_left_m']].to_numpy()
    print(f'{name}: raw={len(raw)}, processed={len(processed)}, length={path.length:.6f} m, '
          f'half-width={widths.min():.3f}..{widths.max():.3f} m, '
          f'mean spacing={path.ds.mean():.6f} m, closing={path.ds[-1]:.6f} m')
    return processed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tracks', nargs='+', default=['spielberg', 'monza'])
    parser.add_argument('--spacing', type=float, default=5.0)
    args = parser.parse_args()
    try:
        for name in args.tracks:
            prepare(name, args.spacing)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f'Track preparation failed: {exc}\n')


if __name__ == '__main__':
    main()
