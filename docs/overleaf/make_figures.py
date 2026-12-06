"""Regenerate circuit figures with the project's Python environment.

Run python make_figures.py PATH_TO_PROJECT. Overleaf uses the supplied PDFs.
"""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from apexline.baselines import load_processed_track
from apexline.fitness import Fitness
from apexline.optimisers import HillClimbing
from apexline.vehicle import VehicleModel

out = Path(__file__).resolve().parent / "figures"
out.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "axes.labelcolor": "black"})
vehicle = VehicleModel()
fig, axes = plt.subplots(2, 2, figsize=(7.2, 4.35), layout="constrained",
                         gridspec_kw={"height_ratios": [1.6, 1]})
for j, name in enumerate(("spielberg", "monza")):
    track = load_processed_track(name, vehicle)
    path = track.path_from_offsets(np.zeros(track.n_control_points))
    speed = vehicle.speed_profile(path)
    points = np.column_stack((path.x, path.y))
    points -= points.min(axis=0)
    points /= 1000
    ax = axes[0, j]
    loop = np.vstack((points, points[0]))
    ax.plot(*loop.T, color="black", linewidth=1.25)
    slow = np.argmin(speed)
    ax.plot(*points[slow], "o", markerfacecolor="white", markeredgecolor="black", markersize=5)
    ax.set_aspect("equal")
    ax.set_title(name.title(), fontweight="bold")
    ax.set_xlabel("Local x (km)")
    ax.set_ylabel("Local y (km)")
    ax = axes[1, j]
    ax.plot(np.append(path.s, path.length) / 1000, np.append(speed, speed[0]),
            color="black", linewidth=1.2)
    ax.set(xlim=(0, path.length / 1000), ylim=(0, 100), xlabel="Distance along lap (km)",
           ylabel="Speed (m/s)")
    ax.plot(path.s[slow] / 1000, speed[slow], "o", markerfacecolor="white", markeredgecolor="black", markersize=5)
    print(name, len(speed), path.length, speed.min(), speed.max(), vehicle.lap_time(path))
fig.savefig(out / "circuit-speed.pdf", bbox_inches="tight")

# Show the same corner in plan view and in centreline coordinates.
track = load_processed_track("spielberg", vehicle)
centre = track.path_from_offsets(np.zeros(track.n_control_points))
fitness = Fitness(track, vehicle)
genes, score = HillClimbing(fitness, track.n_control_points, 300, 42).optimise()
assert fitness(genes) == score and fitness.last_result.valid
path = track.path_from_offsets(genes)
apex = np.argmax(np.abs(centre.kappa))
ix = np.arange(apex - 15, apex + 16)
xy = np.column_stack((track.x, track.y))
normals = np.column_stack((track.nx, track.ny))
left = xy + normals * track.w_left[:, None]
right = xy - normals * track.w_right[:, None]
origin = xy[apex]
fig, (plan, lateral) = plt.subplots(1, 2, figsize=(7.0, 1.85), layout="constrained")
road = np.concatenate([left[ix], right[ix][::-1]]) - origin
plan.fill(*road.T, facecolor="white", edgecolor="black", linewidth=0.7)
plan.plot(*(xy[ix] - origin).T, "--", color="black", label="Centreline", linewidth=1)
plan.plot(path.x[ix] - origin[0], path.y[ix] - origin[1], color="black", label="HC line")
plan.set(aspect="equal", xlabel="Local x (m)", ylabel="Local y (m)")
plan.legend(frameon=False, fontsize=7)
distance = centre.s[ix] - centre.s[apex]
offset = path.u[ix] * np.where(path.u[ix] >= 0, track.w_left[ix] - track.margin_m,
                               track.w_right[ix] - track.margin_m)
for width in (-track.w_right[ix] + track.margin_m, track.w_left[ix] - track.margin_m):
    lateral.plot(distance, width, "k:", linewidth=1)
lateral.plot([], [], "k:", label="Usable boundary")
lateral.axhline(0, ls="--", color="black", lw=1)
lateral.plot(distance, offset, color="black")
lateral.set(xlabel="Distance from peak curvature (m)", ylabel="Leftward offset (m)")
lateral.legend(loc="lower right", frameon=False, fontsize=7)
fig.savefig(out / "corner-line.pdf", bbox_inches="tight")
print("Illustrative Spielberg HC lap", fitness.last_result.lap_time)
