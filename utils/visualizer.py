import json
import os
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx
import numpy as np

# ─────────────────────────────────────────────────────────────────────────────
# Visualizer for Assembly Line Balancing Project
# Produces 6 charts required by the project
# ─────────────────────────────────────────────────────────────────────────────

# Color scheme
COLORS = {
    "A": "#E74C3C",   # red    — Soldering station
    "B": "#3498DB",   # blue   — Testing rig
    "C": "#2ECC71",   # green  — General bench
}
SOLVER_COLOR    = "#2C3E50"   # dark navy
HEURISTIC_COLOR = "#E67E22"   # orange


def load_json(filepath):
    with open(filepath, "r") as f:
        return json.load(f)


def get_paths(instance_name):
    base        = os.path.dirname(os.path.abspath(__file__))
    data_dir    = os.path.join(base, "..", "data")
    results_dir = os.path.join(base, "..", "results")
    figures_dir = os.path.join(base, "..", "figures")
    os.makedirs(figures_dir, exist_ok=True)
    return data_dir, results_dir, figures_dir


# ─────────────────────────────────────────────────────────────────────────────
# Chart 1: Precedence Graph
# ─────────────────────────────────────────────────────────────────────────────
def plot_precedence_graph(instance_name="small"):
    data_dir, _, figures_dir = get_paths(instance_name)
    data     = load_json(os.path.join(data_dir, f"instance_{instance_name}.json"))
    tasks    = data["tasks"]
    edges    = data["precedence"]

    equipment = {t["task_id"]: t["equipment_type"] for t in tasks}
    duration  = {t["task_id"]: t["duration_sec"]   for t in tasks}

    G = nx.DiGraph()
    for t in tasks:
        G.add_node(t["task_id"])
    for e in edges:
        G.add_edge(e["predecessor_id"], e["successor_id"])

    node_colors = [COLORS[equipment[n]] for n in G.nodes()]

    try:
        pos = nx.nx_agraph.graphviz_layout(G, prog="dot")
    except Exception:
        pos = nx.spring_layout(G, seed=42, k=2.0)

    fig, ax = plt.subplots(figsize=(14, 8))
    nx.draw_networkx_nodes(G, pos, node_color=node_colors,
                           node_size=800, ax=ax, alpha=0.9)
    nx.draw_networkx_edges(G, pos, ax=ax, arrows=True,
                           arrowsize=20, edge_color="#555555",
                           connectionstyle="arc3,rad=0.1", width=1.5)
    labels = {n: f"T{n}\n{duration[n]}s" for n in G.nodes()}
    nx.draw_networkx_labels(G, pos, labels, font_size=7,
                            font_color="white", font_weight="bold", ax=ax)

    legend = [
        mpatches.Patch(color=COLORS["A"], label="Equipment A (Soldering)"),
        mpatches.Patch(color=COLORS["B"], label="Equipment B (Testing)"),
        mpatches.Patch(color=COLORS["C"], label="Equipment C (General)"),
    ]
    ax.legend(handles=legend, loc="upper left", fontsize=10)
    ax.set_title(f"Task Precedence Graph — {instance_name.capitalize()} Instance "
                 f"({len(tasks)} tasks, {len(edges)} precedence edges)",
                 fontsize=13, fontweight="bold")
    ax.axis("off")
    plt.tight_layout()

    out = os.path.join(figures_dir, f"chart1_precedence_{instance_name}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 2: Workstation Assignment (Gantt-style)
# ─────────────────────────────────────────────────────────────────────────────
def plot_assignment(instance_name="small", method="solver"):
    data_dir, results_dir, figures_dir = get_paths(instance_name)
    data    = load_json(os.path.join(data_dir,
                                     f"instance_{instance_name}.json"))
    prefix  = "solver" if method == "solver" else "heuristic"
    results = load_json(os.path.join(results_dir,
                                     f"{prefix}_{instance_name}.json"))

    equipment = {t["task_id"]: t["equipment_type"] for t in data["tasks"]}
    duration  = {t["task_id"]: t["duration_sec"]   for t in data["tasks"]}
    CT        = data["cycle_time"]

    assignment = results["assignment"]
    stations   = sorted(assignment.keys(), key=lambda x: int(x))

    fig, ax = plt.subplots(figsize=(14, max(6, len(stations) * 0.55)))

    for row_idx, station_key in enumerate(stations):
        task_list = assignment[station_key]
        x_start   = 0
        for task_id in task_list:
            dur = duration[task_id]
            eq  = equipment[task_id]
            ax.barh(row_idx, dur, left=x_start, height=0.6,
                    color=COLORS[eq], edgecolor="white", linewidth=0.8,
                    alpha=0.85)
            if dur > 8:
                ax.text(x_start + dur / 2, row_idx,
                        f"T{task_id}", ha="center", va="center",
                        fontsize=7, color="white", fontweight="bold")
            x_start += dur

    # Cycle time line
    ax.axvline(x=CT, color="red", linewidth=2,
               linestyle="--", label=f"Cycle Time = {CT}s")

    ax.set_yticks(range(len(stations)))
    ax.set_yticklabels([f"Station {s}" for s in stations], fontsize=9)
    ax.set_xlabel("Time (seconds)", fontsize=11)
    ax.set_title(f"Workstation Assignment — {instance_name.capitalize()} "
                 f"({method.upper()}, {len(stations)} stations)",
                 fontsize=13, fontweight="bold")

    legend = [
        mpatches.Patch(color=COLORS["A"], label="Equipment A"),
        mpatches.Patch(color=COLORS["B"], label="Equipment B"),
        mpatches.Patch(color=COLORS["C"], label="Equipment C"),
        mpatches.Patch(color="red",       label=f"Cycle Time {CT}s"),
    ]
    ax.legend(handles=legend, loc="lower right", fontsize=9)
    ax.set_xlim(0, CT + 20)
    plt.tight_layout()

    out = os.path.join(figures_dir,
                       f"chart2_assignment_{instance_name}_{method}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 3: Workload Balance Bar Chart
# ─────────────────────────────────────────────────────────────────────────────
def plot_workload_balance(instance_name="small", method="solver"):
    data_dir, results_dir, figures_dir = get_paths(instance_name)
    data    = load_json(os.path.join(data_dir,
                                     f"instance_{instance_name}.json"))
    prefix  = "solver" if method == "solver" else "heuristic"
    results = load_json(os.path.join(results_dir,
                                     f"{prefix}_{instance_name}.json"))

    CT       = data["cycle_time"]
    workload = results["workload_per_station"]
    stations = sorted(workload.keys(), key=lambda x: int(x))
    loads    = [workload[s] for s in stations]
    utils    = [l / CT * 100 for l in loads]

    colors = ["#E74C3C" if u > 90 else
              "#F39C12" if u > 70 else
              "#2ECC71" for u in utils]

    fig, ax = plt.subplots(figsize=(14, 5))
    bars = ax.bar(range(len(stations)), loads,
                  color=colors, edgecolor="white", linewidth=0.8, alpha=0.9)

    ax.axhline(y=CT, color="red", linewidth=2,
               linestyle="--", label=f"Cycle Time = {CT}s")
    avg_load = np.mean(loads)
    ax.axhline(y=avg_load, color="#9B59B6", linewidth=1.5,
               linestyle=":", label=f"Avg Load = {avg_load:.0f}s")

    for bar, load, util in zip(bars, loads, utils):
        ax.text(bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 3,
                f"{util:.0f}%", ha="center", va="bottom",
                fontsize=8, fontweight="bold")

    ax.set_xticks(range(len(stations)))
    ax.set_xticklabels([f"S{s}" for s in stations],
                       fontsize=8, rotation=45)
    ax.set_ylabel("Workload (seconds)", fontsize=11)
    ax.set_xlabel("Workstation", fontsize=11)
    ax.set_title(f"Workload Balance per Station — {instance_name.capitalize()} "
                 f"({method.upper()})",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=10)
    ax.set_ylim(0, CT + 30)

    legend2 = [
        mpatches.Patch(color="#E74C3C", label="> 90% utilization"),
        mpatches.Patch(color="#F39C12", label="70–90% utilization"),
        mpatches.Patch(color="#2ECC71", label="< 70% utilization"),
    ]
    ax.legend(handles=legend2 + ax.get_legend_handles_labels()[0][2:],
              fontsize=9, loc="upper right")

    plt.tight_layout()
    out = os.path.join(figures_dir,
                       f"chart3_workload_{instance_name}_{method}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 4: Runtime Comparison
# ─────────────────────────────────────────────────────────────────────────────
def plot_runtime_comparison():
    _, results_dir, figures_dir = get_paths("small")

    instances = ["small", "medium", "large", "xlarge"]
    labels = ["Small\n(20 tasks)", "Medium\n(40 tasks)", "Large\n(70 tasks)", "XLarge\n(100 tasks)"]

    solver_times    = []
    heuristic_times = []

    for inst in instances:
        s = load_json(os.path.join(results_dir, f"solver_{inst}.json"))
        h = load_json(os.path.join(results_dir, f"heuristic_{inst}.json"))
        solver_times.append(s["runtime_seconds"])
        heuristic_times.append(h["runtime_seconds"])

    x     = np.arange(len(instances))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 6))
    bars1 = ax.bar(x - width/2, solver_times, width,
                   label="MILP Solver (CBC)",
                   color=SOLVER_COLOR, alpha=0.85, edgecolor="white")
    bars2 = ax.bar(x + width/2, heuristic_times, width,
                   label="RPW Heuristic",
                   color=HEURISTIC_COLOR, alpha=0.85, edgecolor="white")

    for bar, val in zip(bars1, solver_times):
        ax.text(bar.get_x() + bar.get_width()/2,
                bar.get_height() + 0.02,
                f"{val:.2f}s", ha="center", va="bottom",
                fontsize=9, fontweight="bold", color=SOLVER_COLOR)

    for bar, val in zip(bars2, heuristic_times):
        label = f"{val*1000:.1f}ms" if val < 1 else f"{val:.2f}s"
        ax.text(bar.get_x() + bar.get_width()/2,
                bar.get_height() + 0.02,
                label, ha="center", va="bottom",
                fontsize=9, fontweight="bold", color=HEURISTIC_COLOR)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylabel("Runtime (seconds)", fontsize=11)
    ax.set_title("Runtime Comparison: MILP Solver vs RPW Heuristic",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=11)
    ax.set_ylim(0, max(solver_times) * 1.25)
    plt.tight_layout()

    out = os.path.join(figures_dir, "chart4_runtime_comparison.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 5: Solution Quality Comparison
# ─────────────────────────────────────────────────────────────────────────────
def plot_solution_quality():
    _, results_dir, figures_dir = get_paths("small")

    instances = ["small", "medium", "large", "xlarge"]
    labels = ["Small\n(20 tasks)", "Medium\n(40 tasks)", "Large\n(70 tasks)", "XLarge\n(100 tasks)"]

    solver_stations    = []
    heuristic_stations = []

    for inst in instances:
        s = load_json(os.path.join(results_dir, f"solver_{inst}.json"))
        h = load_json(os.path.join(results_dir, f"heuristic_{inst}.json"))
        solver_stations.append(s["workstations_used"])
        heuristic_stations.append(h["workstations_used"])

    x     = np.arange(len(instances))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 6))
    bars1 = ax.bar(x - width/2, solver_stations, width,
                   label="MILP/CBC incumbent",
                   color=SOLVER_COLOR, alpha=0.85, edgecolor="white")
    bars2 = ax.bar(x + width/2, heuristic_stations, width,
                   label="RPW Heuristic",
                   color=HEURISTIC_COLOR, alpha=0.85, edgecolor="white")

    for bar, val in zip(bars1, solver_stations):
        ax.text(bar.get_x() + bar.get_width()/2,
                bar.get_height() + 0.1,
                str(val), ha="center", va="bottom",
                fontsize=12, fontweight="bold", color=SOLVER_COLOR)

    for bar, val in zip(bars2, heuristic_stations):
        ax.text(bar.get_x() + bar.get_width()/2,
                bar.get_height() + 0.1,
                str(val), ha="center", va="bottom",
                fontsize=12, fontweight="bold", color=HEURISTIC_COLOR)

    # RPW station increase labels, not MIP gaps
    for i, (s, h) in enumerate(zip(solver_stations, heuristic_stations)):
        gap = (h - s) / s * 100
        color = "#27AE60" if gap <= 0 else "#E74C3C"
        sign  = "+" if gap > 0 else ""
        ax.text(i, max(s, h) + 1.2,
                f"RPW +{gap:.1f}%" if gap > 0 else "RPW same",
                ha="center", fontsize=9,
                color=color, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=11)
    ax.set_ylabel("Number of Workstations", fontsize=11)
    ax.set_title("Solution Quality: MILP Solver vs RPW Heuristic",
                 fontsize=13, fontweight="bold")
    ax.legend(fontsize=11)
    ax.set_ylim(0, max(max(solver_stations), max(heuristic_stations)) + 4)
    plt.tight_layout()

    plt.figtext(0.5, 0.01,
                "Small/medium: proven optimal (MIP gap = 0%). "
                "Large/xlarge: feasible time-limit incumbents, not proven optima. "
                "See Part I result table for MIP gaps.",
                ha="center", fontsize=8, style="italic", color="#555555")
    out = os.path.join(figures_dir, "chart5_solution_quality.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 6: Ergonomic Load Heatmap
# ─────────────────────────────────────────────────────────────────────────────
def plot_ergonomic_heatmap(instance_name="medium", method="solver"):
    data_dir, results_dir, figures_dir = get_paths(instance_name)
    data    = load_json(os.path.join(data_dir,
                                     f"instance_{instance_name}.json"))
    prefix  = "solver" if method == "solver" else "heuristic"
    results = load_json(os.path.join(results_dir,
                                     f"{prefix}_{instance_name}.json"))

    ergo_map  = {t["task_id"]: t["ergonomic_load"] for t in data["tasks"]}
    MAX_ERGO  = data["max_ergonomic_load"]
    assignment = results["assignment"]
    stations   = sorted(assignment.keys(), key=lambda x: int(x))

    ergo_totals = []
    for s in stations:
        total = sum(ergo_map[tid] for tid in assignment[s])
        ergo_totals.append(total)

    ergo_array = np.array(ergo_totals).reshape(1, -1)

    fig, ax = plt.subplots(figsize=(max(8, len(stations) * 0.7), 3))
    im = ax.imshow(ergo_array, cmap="RdYlGn_r",
                   vmin=0, vmax=MAX_ERGO, aspect="auto")

    ax.set_xticks(range(len(stations)))
    ax.set_xticklabels([f"S{s}" for s in stations],
                       fontsize=9, rotation=45)
    ax.set_yticks([])

    for j, val in enumerate(ergo_totals):
        color = "white" if val > MAX_ERGO * 0.6 else "black"
        ax.text(j, 0, str(val), ha="center", va="center",
                fontsize=10, fontweight="bold", color=color)

    cbar = plt.colorbar(im, ax=ax, orientation="horizontal",
                        pad=0.35, fraction=0.08)
    cbar.set_label(f"Ergonomic Load (max = {MAX_ERGO})", fontsize=10)

    ax.set_title(f"Ergonomic Load per Workstation — "
                 f"{instance_name.capitalize()} ({method.upper()})",
                 fontsize=12, fontweight="bold")
    plt.tight_layout()

    out = os.path.join(figures_dir,
                       f"chart6_ergonomic_{instance_name}_{method}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Part II Chart 7: Sequence Strip  (goal-chasing vs naive batch)
# Shows the first N_SHOW positions of the sequence as a colour-coded strip.
# Each column = one sequence position; colour = product type.
# ─────────────────────────────────────────────────────────────────────────────

# Colour map for the 10 product types (deliberately distinct)
PRODUCT_COLORS = {
    "PCB-STD": "#2C3E50",   # dark navy
    "PCB-HPW": "#E74C3C",   # red
    "PCB-CMP": "#3498DB",   # blue
    "PCB-IO":  "#2ECC71",   # green
    "PCB-HTP": "#F39C12",   # orange
    "PCB-LOW": "#9B59B6",   # purple
    "PCB-MAR": "#1ABC9C",   # teal
    "PCB-AER": "#E67E22",   # amber
    "PCB-MED": "#34495E",   # grey-navy
    "PCB-OEM": "#D35400",   # burnt orange
}

PRODUCT_CODES_ORDERED = [
    "PCB-STD", "PCB-HPW", "PCB-CMP", "PCB-IO", "PCB-HTP",
    "PCB-LOW", "PCB-MAR", "PCB-AER", "PCB-MED", "PCB-OEM",
]


def plot_sequence_strip(scenario_name="imbalanced", order_size=30,
                        n_show=30):
    """
    Chart 7 — Sequence strip comparing goal-chasing vs naive batch ordering.

    Reads the goal-chasing result JSON and the matching order book JSON.
    Displays the first n_show positions as a colour-coded horizontal strip.
    The top row is the goal-chasing sequence (level); the bottom row is the
    naive batch sequence (all same-type boards together).

    Parameters
    ----------
    scenario_name : str   —  "balanced", "imbalanced", or "stressed"
    order_size : int      —  10, 30, 100, or 200
    n_show : int          —  how many positions to display (default: 30)
    """
    _, results_dir, figures_dir = get_paths("medium")
    base_dir    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    data_dir    = os.path.join(base_dir, "data")
    seq_res_dir = os.path.join(base_dir, "results_sequencing")
    orders_dir  = os.path.join(data_dir, "orders")

    h_path  = os.path.join(seq_res_dir,
                           f"mmsp_heuristic_{scenario_name}_{order_size}.json")
    ob_path = os.path.join(orders_dir,
                           f"orders_{scenario_name}_{order_size}.json")

    if not os.path.exists(h_path):
        print(f"  No file: {h_path}  — run run_engine_sequencing.py first")
        return
    if not os.path.exists(ob_path):
        print(f"  No file: {ob_path}  — run run_engine_sequencing.py first")
        return

    h_data = load_json(h_path)
    ob     = load_json(ob_path)

    goal_seq  = h_data["sequence"][:n_show]
    naive_seq = ob.get("naive_order_list", [])[:n_show]

    actual_n  = min(n_show, len(goal_seq), len(naive_seq))

    fig, axes = plt.subplots(2, 1, figsize=(max(10, actual_n * 0.5), 3.5))
    titles    = [
        f"Goal-Chasing (levelled)  —  {scenario_name} / {order_size} orders",
        "Naive Batch  (all same-type together)",
    ]

    for ax, seq, title in zip(axes, [goal_seq, naive_seq], titles):
        for col_idx, code in enumerate(seq):
            color = PRODUCT_COLORS.get(code, "#AAAAAA")
            ax.barh(0, 1, left=col_idx, height=0.8,
                    color=color, edgecolor="white", linewidth=0.5)
            # Label inside the bar only if wide enough to read
            ax.text(col_idx + 0.5, 0, code.replace("PCB-", ""),
                    ha="center", va="center", fontsize=6,
                    color="white", fontweight="bold")

        ax.set_xlim(0, actual_n)
        ax.set_ylim(-0.5, 0.5)
        ax.set_yticks([])
        ax.set_xlabel("Sequence position", fontsize=9)
        ax.set_title(title, fontsize=10, fontweight="bold")

    # Shared legend
    legend_handles = [
        mpatches.Patch(color=PRODUCT_COLORS[code], label=code)
        for code in PRODUCT_CODES_ORDERED
        if code in PRODUCT_COLORS
    ]
    fig.legend(handles=legend_handles, loc="lower center",
               ncol=5, fontsize=8, bbox_to_anchor=(0.5, -0.05))

    plt.suptitle(
        f"Sequence Comparison — First {actual_n} Positions",
        fontsize=12, fontweight="bold"
    )
    plt.tight_layout(rect=[0, 0.08, 1, 1])

    out = os.path.join(figures_dir,
                       f"chart7_sequence_{scenario_name}_{order_size}.png")
    os.makedirs(figures_dir, exist_ok=True)
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Part II Chart 8: Overload per station across scenarios
# Bar chart: x = stations, bars grouped by scenario, y = total overload (s).
# Shows which stations become bottlenecks under each demand mix.
# ─────────────────────────────────────────────────────────────────────────────

SCENARIO_COLORS = {
    "balanced":   "#2ECC71",   # green  — no stress
    "imbalanced": "#F39C12",   # orange — moderate stress
    "stressed":   "#E74C3C",   # red    — heavy stress
}


def plot_overload_by_station(order_size=30, method="heuristic"):
    """
    Chart 8 — Station overload comparison across demand scenarios.

    For each scenario (balanced / imbalanced / stressed) and a fixed
    order-book size, draws a grouped bar chart showing how much total
    overload (seconds) accumulates at each workstation.

    Parameters
    ----------
    order_size : int   —  which order-book size to display (default: 30)
    method : str       —  "heuristic" (goal chasing) or "solver" (MMSP MILP)
    """
    _, _, figures_dir = get_paths("medium")
    base_dir    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    seq_res_dir = os.path.join(base_dir, "results_sequencing")
    os.makedirs(figures_dir, exist_ok=True)

    scenarios = ["balanced", "imbalanced", "stressed"]
    prefix    = "heuristic" if method == "heuristic" else "solver"

    # Load result files
    all_data = {}
    for sc in scenarios:
        fname = (f"mmsp_{prefix}_{sc}_{order_size}.json"
                 if method == "heuristic"
                 else f"mmsp_solver_{sc}_{order_size}.json")
        fpath = os.path.join(seq_res_dir, fname)
        if os.path.exists(fpath):
            all_data[sc] = load_json(fpath)
        else:
            print(f"  No file: {fpath}  — skipping scenario {sc}")

    if not all_data:
        print("  No result files found for Chart 8.  "
              "Run run_engine_sequencing.py first.")
        return

    # Collect all station IDs from all loaded results
    all_station_ids = set()
    for d in all_data.values():
        all_station_ids.update(d["overload_per_station"].keys())
    stations_sorted = sorted(all_station_ids, key=lambda x: int(x))

    n_stations  = len(stations_sorted)
    n_scenarios = len(all_data)
    bar_width   = 0.25
    x           = np.arange(n_stations)

    fig, ax = plt.subplots(figsize=(max(10, n_stations * 0.6), 5))

    for sc_idx, (sc, data) in enumerate(all_data.items()):
        overloads = [
            data["overload_per_station"].get(stn_id, 0.0)
            for stn_id in stations_sorted
        ]
        offset = (sc_idx - n_scenarios / 2 + 0.5) * bar_width
        bars   = ax.bar(x + offset, overloads, bar_width,
                        label=sc.capitalize(),
                        color=SCENARIO_COLORS.get(sc, "#888888"),
                        alpha=0.85, edgecolor="white")

        # Add value labels above bars that are tall enough to be readable
        for bar, val in zip(bars, overloads):
            if val > 0.5:
                ax.text(bar.get_x() + bar.get_width() / 2,
                        bar.get_height() + 0.5,
                        f"{val:.0f}s",
                        ha="center", va="bottom", fontsize=7, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([f"Stn {s}" for s in stations_sorted],
                       fontsize=8, rotation=45)
    ax.set_ylabel("Total overload per station (seconds)", fontsize=11)
    ax.set_xlabel("Workstation", fontsize=11)
    ax.set_title(
        f"Sequence-invariant station demand pressure — {order_size} Orders "
        f"({method.upper()})",
        fontsize=13, fontweight="bold"
    )
    ax.legend(fontsize=10)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.2)   # 20 % headroom for labels
    plt.figtext(0.5, 0.01,
                "Total overload has no sequence-position index — it is identical for any sequence order. "
                "This chart shows structural workload risk per station, not sequencing quality.",
                ha="center", fontsize=8, style="italic", color="#555555")
    plt.tight_layout()

    out = os.path.join(figures_dir,
                       f"chart8_overload_by_station_{order_size}_{method}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Part II Chart 9: MILP vs goal-chasing — overload & runtime comparison
# Two sub-plots side by side:
#   Left  — total overload (all scenario × size combinations)
#   Right — runtime in seconds (log scale to show the speed gap)
# ─────────────────────────────────────────────────────────────────────────────

def plot_mmsp_comparison():
    """
    Chart 9 — Three-way peak buffer comparison:
    Naive Batch vs Goal Chasing vs Selected Solution.

    The selected solution is either the MILP/CBC incumbent or a Goal-Chasing fallback.
    When MILP status is Optimal, optimality is proven for the implemented objective.
    When MILP hits the time limit, the result is feasible but not proven optimal.

    Left panel  — peak buffer pressure (slots = peak_buffer_sec / CT) for all 12
                  scenario × size combinations.
    Right panel — runtime (seconds, log scale); shows goal chasing is orders of
                  magnitude faster than the MILP solver.

    This replaces the old overload comparison, which was sequence-invariant and
    therefore uninformative as a sequencing metric.
    """
    _, _, figures_dir = get_paths("medium")
    base_dir    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    seq_res_dir = os.path.join(base_dir, "results_sequencing")
    os.makedirs(figures_dir, exist_ok=True)

    scenarios = ["balanced", "imbalanced", "stressed"]
    sizes     = [10, 30, 100, 200]

    labels        = []
    naive_peaks   = []
    gc_peaks      = []
    milp_peaks    = []
    milp_runtime  = []
    gc_runtime    = []
    milp_statuses = []
    milp_fallbacks = []

    NAIVE_COLOR = "#95A5A6"  # grey for naive batch

    for sc in scenarios:
        for sz in sizes:
            label  = f"{sc[:3].upper()}/{sz}"
            m_path = os.path.join(seq_res_dir, f"mmsp_solver_{sc}_{sz}.json")
            h_path = os.path.join(seq_res_dir, f"mmsp_heuristic_{sc}_{sz}.json")

            if not (os.path.exists(m_path) and os.path.exists(h_path)):
                continue

            m = load_json(m_path)
            h = load_json(h_path)

            # MILP peak buffer — use selected_peak_slots (MILP incumbent or GC fallback)
            ml_pk = m.get("selected_peak_slots", m.get("peak_buffer_slots"))
            ml_rt = m.get("runtime_seconds", 0.0)
            ml_st = m.get("status", "?")
            ml_fb = m.get("gc_fallback_used", False)

            # Goal-chasing peak buffer (from buffer_stats)
            gc_bs = h.get("buffer_stats") or {}
            gc_pk = gc_bs.get("peak_slots")
            gc_rt = max(h.get("runtime_seconds", 1e-4), 1e-4)

            # Naive-batch peak buffer (from naive_buffer_stats in heuristic result)
            nv_bs = h.get("naive_buffer_stats") or {}
            nv_pk = nv_bs.get("peak_slots")

            if ml_pk is None or gc_pk is None or nv_pk is None:
                continue   # skip if any metric is missing

            labels.append(label)
            naive_peaks.append(nv_pk)
            gc_peaks.append(gc_pk)
            milp_peaks.append(ml_pk)
            milp_runtime.append(ml_rt)
            gc_runtime.append(gc_rt)
            milp_statuses.append(ml_st)
            milp_fallbacks.append(ml_fb)

    if not labels:
        print("  No complete result pairs found for Chart 9.  "
              "Run run_engine_sequencing.py with RUN_MILP=True first.")
        return

    n  = len(labels)
    x  = np.arange(n)
    w  = 0.26   # three bars → narrower

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(18, 6))

    # ── Left panel: Three-way peak buffer comparison ───────────────────────
    ax1.bar(x - w,      naive_peaks,  w, label="Naive Batch",  color=NAIVE_COLOR,
            alpha=0.85, edgecolor="white")
    ax1.bar(x,          gc_peaks,     w, label="Goal Chasing", color=HEURISTIC_COLOR,
            alpha=0.85, edgecolor="white")
    ax1.bar(x + w,      milp_peaks,   w, label="Selected (MILP incumbent or GC fallback)",  color=SOLVER_COLOR,
            alpha=0.85, edgecolor="white")

    # Annotate MILP bars with status markers for large instances
    for i, (pk, st, fb) in enumerate(zip(milp_peaks, milp_statuses, milp_fallbacks)):
        if fb:
            marker, mcol = "F", "blue"
        elif "Time" in st:
            marker, mcol = "*", "red"
        else:
            marker, mcol = "", "red"
        if marker:
            ax1.text(x[i] + w, pk + 0.005,
                     marker, ha="center", va="bottom",
                     fontsize=12, color=mcol, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8, rotation=45, ha="right")
    ax1.set_ylabel("Peak buffer (slots = sec / CT)", fontsize=11)
    ax1.set_title("Peak Buffer: Naive Batch vs Goal Chasing vs Selected Solution\n"
                  "(lower is better  |  * = MILP hit time limit  |  F = GC fallback selected)",
                  fontsize=11, fontweight="bold")
    ax1.legend(fontsize=10)

    ax1.text(0.5, 0.97,
             "When MILP=Optimal: MILP ≤ min(GC, Naive) guaranteed.\n"
             "GC ≤ Naive: empirical, not guaranteed.\n"
             "When MILP=Time Limit: ranking is empirical (see *).\n"
             "Peak buffer is SEQUENCE-DEPENDENT (unlike total overload).",
             ha="center", va="top", transform=ax1.transAxes,
             fontsize=8, color="#444444",
             bbox=dict(facecolor="lightyellow", edgecolor="#CCCCCC",
                       boxstyle="round,pad=0.3"))

    # ── Right panel: Runtime comparison (log scale) ────────────────────────
    ax2.bar(x - w / 2, milp_runtime, w,
            label="Buffer MILP (CBC)", color=SOLVER_COLOR,
            alpha=0.85, edgecolor="white")
    ax2.bar(x + w / 2, gc_runtime,   w,
            label="Goal Chasing",      color=HEURISTIC_COLOR,
            alpha=0.85, edgecolor="white")

    ax2.set_yscale("log")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8, rotation=45, ha="right")
    ax2.set_ylabel("Runtime (seconds, log scale)", fontsize=11)
    ax2.set_title("Runtime: Buffer MILP vs Goal Chasing\n"
                  "(Goal Chasing: < 1ms;  MILP: seconds–minutes)",
                  fontsize=11, fontweight="bold")
    ax2.legend(fontsize=10)

    plt.suptitle(
        "Chart 9 — Part II: Peak Buffer Minimisation — Three-Way Method Comparison",
        fontsize=13, fontweight="bold"
    )
    plt.tight_layout()

    out = os.path.join(figures_dir, "chart9_mmsp_comparison.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.show()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Chart 10: Buffer dynamics — fill-and-empty simulation
# ─────────────────────────────────────────────────────────────────────────────

def plot_buffer_dynamics(scenario_name="imbalanced", order_size=30,
                         part1_instance="medium", part1_method="solver"):
    """
    Chart 10: Inter-station buffer level over the production sequence.

    Shows B[k_peak, n] at the bottleneck station for both the goal-chasing
    sequence and the naive batch sequence side-by-side.  The fill-and-drain
    pattern is the direct answer to the professor's question:
      'You have to allow the buffer to fill and to empty again.'

    Goal chasing interleaves heavy and light boards so the buffer drains
    after every peak.  Naive batching keeps heavy boards consecutive so
    the buffer fills to N_batch * overload[k] before it can start draining.
    """
    base_dir    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    data_dir    = os.path.join(base_dir, "data")
    results_dir = os.path.join(base_dir, "results")
    seq_dir     = os.path.join(base_dir, "results_sequencing")
    _, _, figures_dir = get_paths(part1_instance)

    # ── Load data ─────────────────────────────────────────────────────────────
    inst  = load_json(os.path.join(data_dir, f"instance_{part1_instance}.json"))
    res   = load_json(os.path.join(results_dir, f"{part1_method}_{part1_instance}.json"))
    prods = load_json(os.path.join(data_dir, "products.json"))["products"]

    assignment    = res["assignment"]
    product_codes = [p["code"] for p in prods]

    # Build t[k,p] using duration_sec_original
    task_info = {}
    for task in inst["tasks"]:
        tid = task["task_id"]
        baseline = task.get("duration_sec_original", task["duration_sec"])
        task_info[tid] = {"baseline": baseline, "equipment_type": task["equipment_type"]}

    mult_by_product = {}
    for p in prods:
        mult_by_product[p["code"]] = {"A": p["mult_A"], "B": p["mult_B"], "C": p["mult_C"]}

    t = {}
    for station_key, task_ids in assignment.items():
        k = int(station_key)
        for p_code in product_codes:
            load = sum(
                task_info[tid]["baseline"] * mult_by_product[p_code][task_info[tid]["equipment_type"]]
                for tid in task_ids
            )
            t[(k, p_code)] = round(load, 2)

    stations = sorted(int(k) for k in assignment.keys())
    CT = inst["cycle_time"]

    # Load sequences
    orders     = load_json(os.path.join(data_dir, "orders", f"orders_{scenario_name}_{order_size}.json"))
    naive_seq  = orders.get("naive_order_list", [])

    gc_file = os.path.join(seq_dir, f"mmsp_heuristic_{scenario_name}_{order_size}.json")
    if not os.path.exists(gc_file):
        print(f"  WARNING: {gc_file} not found — run run_engine_sequencing.py first.")
        return
    gc_result = load_json(gc_file)
    gc_seq = gc_result["sequence"]

    # Identify the bottleneck station (highest peak buffer under naive batch)
    def simulate_buffer(seq):
        buf = {k: 0.0 for k in stations}
        history = {k: [] for k in stations}
        for p in seq:
            for k in stations:
                load     = t[(k, p)]
                overload = max(0.0, load - CT)
                idle     = max(0.0, CT - load)
                buf[k]   = max(0.0, buf[k] + overload - idle)
                history[k].append(buf[k])
        return history

    naive_history = simulate_buffer(naive_seq)
    gc_history    = simulate_buffer(gc_seq)

    # Pick the station with the highest naive peak
    peak_k = max(stations, key=lambda k: max(naive_history[k]))

    # ── Plot ──────────────────────────────────────────────────────────────────
    fig, axes = plt.subplots(2, 1, figsize=(13, 7), sharex=True)

    positions = list(range(1, order_size + 1))

    # Subplot A: Naive batch
    naive_slots = [v / CT for v in naive_history[peak_k]]
    axes[0].fill_between(positions, naive_slots, alpha=0.35, color="#E74C3C")
    axes[0].plot(positions, naive_slots, color="#E74C3C", linewidth=1.5,
                 label=f"Buffer level (Station {peak_k})")
    axes[0].axhline(1.0, color="#2C3E50", linestyle="--", linewidth=0.9,
                    label="1 buffer slot")
    axes[0].set_ylabel("Buffer level (slots)", fontsize=11)
    axes[0].set_title(
        f"Naive Batch Sequence — buffer fills to {max(naive_slots):.2f} slots "
        f"(all same-type boards batched together)",
        fontsize=12, fontweight="bold"
    )
    axes[0].legend(fontsize=9)
    axes[0].set_ylim(bottom=0)
    axes[0].grid(axis="y", alpha=0.3)

    # Subplot B: Goal chasing
    gc_slots = [v / CT for v in gc_history[peak_k]]
    axes[1].fill_between(positions, gc_slots, alpha=0.35, color="#2980B9")
    axes[1].plot(positions, gc_slots, color="#2980B9", linewidth=1.5,
                 label=f"Buffer level (Station {peak_k})")
    axes[1].axhline(1.0, color="#2C3E50", linestyle="--", linewidth=0.9,
                    label="1 buffer slot")
    axes[1].set_ylabel("Buffer level (slots)", fontsize=11)
    axes[1].set_xlabel("Sequence position", fontsize=11)
    axes[1].set_title(
        f"Goal-Chasing Sequence — peak {max(gc_slots):.2f} slots "
        f"(interleaved: buffer drains between heavy boards)",
        fontsize=12, fontweight="bold"
    )
    axes[1].legend(fontsize=9)
    axes[1].set_ylim(bottom=0)
    axes[1].grid(axis="y", alpha=0.3)

    saving = (1 - max(gc_slots) / max(naive_slots)) * 100 if max(naive_slots) > 0 else 0
    fig.suptitle(
        f"Chart 10: Buffer Dynamics — Station {peak_k}  |  "
        f"{scenario_name.capitalize()} scenario  |  {order_size} boards\n"
        f"Goal chasing reduces peak buffer by {saving:.1f}% vs naive batch",
        fontsize=13, fontweight="bold", y=1.01
    )
    plt.tight_layout()

    out = os.path.join(figures_dir, f"chart10_buffer_dynamics_{scenario_name}_{order_size}.png")
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved -> {out}")


# ─────────────────────────────────────────────────────────────────────────────
# Run all charts at once
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Generating all charts...\n")

    print("Chart 1: Precedence Graph (small instance)")
    plot_precedence_graph("small")

    print("\nChart 2a: Assignment — Solver (medium)")
    plot_assignment("medium", "solver")

    print("\nChart 2b: Assignment — Heuristic (medium)")
    plot_assignment("medium", "heuristic")

    print("\nChart 3a: Workload Balance — Solver (medium)")
    plot_workload_balance("medium", "solver")

    print("\nChart 3b: Workload Balance — Heuristic (medium)")
    plot_workload_balance("medium", "heuristic")

    print("\nChart 4: Runtime Comparison")
    plot_runtime_comparison()

    print("\nChart 5: Solution Quality Comparison")
    plot_solution_quality()

    print("\nChart 6: Ergonomic Heatmap — Solver (medium)")
    plot_ergonomic_heatmap("medium", "solver")

    print("\nChart 7: Sequence Strip — imbalanced / 30 orders")
    plot_sequence_strip("imbalanced", 30, n_show=30)

    print("\nChart 8a: Sequence-invariant station demand pressure — 10 orders")
    plot_overload_by_station(10, method="heuristic")
    
    print("\nChart 8b: Sequence-invariant station demand pressure — 30 orders")
    plot_overload_by_station(30, method="heuristic")

    print("\nChart 9: MMSP MILP vs Goal Chasing comparison")
    plot_mmsp_comparison()

    print("\nChart 10: Buffer dynamics (fill-and-empty) — imbalanced / 30")
    plot_buffer_dynamics("imbalanced", 30)

    print("\nAll charts generated successfully!")