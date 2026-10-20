"""
run_ct_sensitivity.py — Cycle-time sensitivity analysis (professor's "important parameters")

The professor's written guideline asks:
    "How sensitive is the recommendation to changes in important parameters?"

Cycle time (CT) is the most important parameter in any assembly-line design: it
determines the takt rate, the number of stations required, and the peak buffer
pressure that builds up under any non-trivial product mix.

This script reuses the existing Goal-Chasing engine and a Naive-Batch baseline
without re-generating data.  It compares NAIVE BATCH vs GOAL CHASING peak
buffer pressure at four cycle times — 150s, 180s, 210s, 240s — while holding
the Part I line design fixed (medium instance, solver assignment, 14 stations).

The buffer-MILP is intentionally not re-run here, because each MILP run takes
up to 120 s and we evaluate 24 scenario×CT cells; the cheaper Naive-vs-GC
comparison is sufficient to show how the takt rate amplifies buffer pressure.
The result feeds Chart 11:

    CT (s)   Scenario   Order size   Naive peak slots   GC peak slots   Saving %

Run:
    python run_ct_sensitivity.py
"""

import os
import sys
import json
import copy

# Force UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8")

SCRIPT_DIR    = os.path.dirname(os.path.abspath(__file__))
DATA_DIR      = os.path.join(SCRIPT_DIR, "data")
SOLVER_DIR    = os.path.join(SCRIPT_DIR, "solver")
HEURISTIC_DIR = os.path.join(SCRIPT_DIR, "heuristic")
UTILS_DIR     = os.path.join(SCRIPT_DIR, "utils")
RESULTS_DIR   = os.path.join(SCRIPT_DIR, "results")
FIG_DIR       = os.path.join(SCRIPT_DIR, "figures")

for d in (DATA_DIR, SOLVER_DIR, HEURISTIC_DIR, UTILS_DIR):
    sys.path.insert(0, d)

import pulp
from mmsp_solver import (
    load_json,
    build_station_product_loads,
    compute_buffer_requirements,
)


def simulate_buffers_at_ct(scenario, order_size, CT_new,
                            part1_instance="medium", part1_method="solver"):
    """Compute Naive vs GC buffer peaks for one scenario/size at a custom CT.

    We do NOT re-solve Part I at the new CT (that would change the station
    assignment, conflating two effects).  Instead we hold the station
    assignment fixed (from Part I medium @ CT=180s) and ask: "If this same
    line were run at CT_new, how would buffer pressure change?"
    This isolates the impact of takt rate alone.
    """
    inst = load_json(os.path.join(DATA_DIR, f"instance_{part1_instance}.json"))

    prefix = "solver" if part1_method == "solver" else "heuristic"
    p1 = load_json(os.path.join(RESULTS_DIR, f"{prefix}_{part1_instance}.json"))
    assignment = p1["assignment"]

    prods = load_json(os.path.join(DATA_DIR, "products.json"))["products"]
    order_book = load_json(
        os.path.join(DATA_DIR, "orders", f"orders_{scenario}_{order_size}.json")
    )

    t, product_codes = build_station_product_loads(inst, assignment, prods)
    stations = sorted(int(k) for k in assignment.keys())

    naive_seq = order_book.get("naive_order_list", [])

    # Goal-chasing: inline (no need to re-save JSON)
    demand = order_book["demand"]
    current = {p: 0 for p in product_codes}
    remaining = dict(demand)
    gc_seq = []
    N = order_size
    for n in range(1, N + 1):
        best_p, best_dev = None, float("inf")
        for p in product_codes:
            if remaining[p] <= 0:
                continue
            dev = 0.0
            for q in product_codes:
                ideal = (n / N) * demand[q]
                actual = current[q] + (1 if q == p else 0)
                dev += (actual - ideal) ** 2
            if dev < best_dev:
                best_dev, best_p = dev, p
        gc_seq.append(best_p)
        current[best_p] += 1
        remaining[best_p] -= 1

    naive_stats = compute_buffer_requirements(naive_seq, stations, t, CT_new)
    gc_stats    = compute_buffer_requirements(gc_seq,    stations, t, CT_new)

    return {
        "CT":             CT_new,
        "scenario":       scenario,
        "order_size":     order_size,
        "naive_peak":     naive_stats["peak_slots"],
        "gc_peak":        gc_stats["peak_slots"],
        "naive_peak_sec": naive_stats["max_buffer_sec"][
            naive_stats["peak_station"]
        ],
        "gc_peak_sec":    gc_stats["max_buffer_sec"][gc_stats["peak_station"]],
        "saving_pct":     (
            (1 - gc_stats["peak_slots"] / naive_stats["peak_slots"]) * 100
            if naive_stats["peak_slots"] > 0 else 0.0
        ),
        "n_stations":     len(stations),
    }


def main():
    print("=" * 70)
    print("  CT-SENSITIVITY ANALYSIS — Part II")
    print("=" * 70)
    print("  Fixed: Part I = medium / solver assignment (14 stations)")
    print("  Variable: cycle time CT")
    print("  Metric : peak buffer slots (Naive vs Goal Chasing)")
    print()

    cts = [150, 180, 210, 240]
    scenarios = ["balanced", "imbalanced", "stressed"]
    sizes = [30, 100]

    all_rows = []
    print(f"  {'CT (s)':>6}  {'Scenario':<12}  {'Size':>5}  "
          f"{'Naive':>8}  {'GC':>8}  {'Saving':>8}")
    print(f"  {'-' * 65}")
    for ct in cts:
        for sc in scenarios:
            for sz in sizes:
                row = simulate_buffers_at_ct(sc, sz, ct)
                all_rows.append(row)
                print(f"  {ct:>6}  {sc:<12}  {sz:>5}  "
                      f"{row['naive_peak']:>8.3f}  "
                      f"{row['gc_peak']:>8.3f}  "
                      f"{row['saving_pct']:>7.1f}%")
        print()

    out_path = os.path.join(RESULTS_DIR, "ct_sensitivity.json")
    with open(out_path, "w") as f:
        json.dump(all_rows, f, indent=2)
    print(f"  Saved → {out_path}")

    # ── Chart 11 ─────────────────────────────────────────────────────────────
    try:
        import matplotlib.pyplot as plt
        import numpy as np

        os.makedirs(FIG_DIR, exist_ok=True)

        fig, axes = plt.subplots(1, len(scenarios), figsize=(15, 5), sharey=True)
        bar_w = 0.35

        for ax, sc in zip(axes, scenarios):
            sc_rows = [r for r in all_rows if r["scenario"] == sc
                       and r["order_size"] == 100]
            ct_values = [r["CT"] for r in sc_rows]
            naive_pk  = [r["naive_peak"] for r in sc_rows]
            gc_pk     = [r["gc_peak"]    for r in sc_rows]

            x = np.arange(len(ct_values))
            ax.bar(x - bar_w / 2, naive_pk, bar_w, label="Naive batch",
                   color="#95A5A6", alpha=0.85, edgecolor="white")
            ax.bar(x + bar_w / 2, gc_pk,    bar_w, label="Goal Chasing",
                   color="#E67E22", alpha=0.85, edgecolor="white")
            ax.set_xticks(x)
            ax.set_xticklabels([f"CT={ct}s" for ct in ct_values],
                               fontsize=10)
            ax.set_title(f"{sc.capitalize()} (100 orders)", fontsize=11,
                         fontweight="bold")
            ax.set_xlabel("Cycle time", fontsize=10)
            if ax is axes[0]:
                ax.set_ylabel("Peak buffer (slots)", fontsize=11)
            ax.legend(fontsize=9)
            ax.grid(axis="y", alpha=0.3)

            for i, (npk, gpk) in enumerate(zip(naive_pk, gc_pk)):
                ax.text(i - bar_w/2, npk + 0.05, f"{npk:.2f}",
                        ha="center", va="bottom", fontsize=8)
                ax.text(i + bar_w/2, gpk + 0.05, f"{gpk:.2f}",
                        ha="center", va="bottom", fontsize=8)

        plt.suptitle(
            "Chart 11 — CT Sensitivity: Peak Buffer vs Cycle Time\n"
            "(Same line, same orders — faster takt = more buffer pressure)",
            fontsize=13, fontweight="bold"
        )
        plt.figtext(0.5, 0.01,
                    "Fixed 14-station medium line from Part I. "
                    "Part I is not re-solved for each CT. "
                    "This isolates the effect of cycle time on buffer pressure alone.",
                    ha="center", fontsize=8, style="italic", color="#555555")
        plt.tight_layout()
        out = os.path.join(FIG_DIR, "chart11_ct_sensitivity.png")
        plt.savefig(out, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Chart 11 saved → {out}")
    except Exception as e:
        print(f"  WARNING: Chart 11 generation failed: {e}")

    # ── Headline insight ─────────────────────────────────────────────────────
    print()
    print("=" * 70)
    print("  KEY INSIGHT — CT sensitivity")
    print("=" * 70)
    ct180_rows = [r for r in all_rows if r["CT"] == 180 and r["order_size"] == 100]
    ct150_rows = [r for r in all_rows if r["CT"] == 150 and r["order_size"] == 100]
    ct240_rows = [r for r in all_rows if r["CT"] == 240 and r["order_size"] == 100]
    for sc in scenarios:
        r180 = next(r for r in ct180_rows if r["scenario"] == sc)
        r150 = next(r for r in ct150_rows if r["scenario"] == sc)
        r240 = next(r for r in ct240_rows if r["scenario"] == sc)
        print(f"  {sc.capitalize():12}: GC peak  "
              f"CT=150 → {r150['gc_peak']:.2f}  | "
              f"CT=180 → {r180['gc_peak']:.2f}  | "
              f"CT=240 → {r240['gc_peak']:.2f}")
    print()
    print("  Interpretation: shortening the cycle time (faster takt) increases")
    print("  buffer pressure non-linearly. Long CTs absorb variation; short CTs")
    print("  amplify it. This is why Part I and Part II must be designed together.")


if __name__ == "__main__":
    main()