#!/usr/bin/env python3
"""Draw docs/img/eval_progress.png: each rule version on tuned-on and on unseen reports.

    pip install matplotlib && python scripts/plot_progress.py

The numbers are the rows of results/HISTORY.md.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# version: (tuned-on recall, precision), (unseen recall, precision)
RUNS = {
    "v1": ((0.698, 0.831), (0.222, 0.376)),
    "v2": ((0.583, 0.790), (0.490, 0.720)),
    "v3": ((0.728, 0.886), (0.531, 0.655)),
}
TUNED, UNSEEN = "#84b9f3", "#1757ac"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

fig, axes = plt.subplots(1, 2, figsize=(9, 3.7), dpi=160, sharey=True)
for i, (ax, name) in enumerate(
    zip(axes, ("Recall: labelled values found", "Precision: output values correct"), strict=True)
):
    for x, (tuned, unseen) in enumerate(RUNS.values()):
        for dx, value, color in ((-0.18, tuned[i], TUNED), (0.18, unseen[i], UNSEEN)):
            ax.bar(x + dx, value * 100, width=0.33, color=color, zorder=2)
            ax.text(x + dx, value * 100 + 1.5, f"{value:.0%}", ha="center", color=INK, fontsize=10)
    ax.set_title(name, loc="left", fontsize=11, color=INK)
    ax.set_xticks(range(3), [f"rules {v}" for v in RUNS])
    ax.set_ylim(0, 100)
    ax.set_yticks([0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    ax.tick_params(colors=MUTED, length=0)
    ax.spines[:].set_visible(False)
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (TUNED, UNSEEN)]
fig.legend(
    handles,
    ["Reports the rules were tuned on", "Reports never used for tuning"],
    loc="upper left",
    ncols=2,
    frameon=False,
    fontsize=10,
    bbox_to_anchor=(0.035, 1.0),
)
fig.tight_layout(rect=(0, 0, 1, 0.92))
fig.savefig("docs/img/eval_progress.png")
