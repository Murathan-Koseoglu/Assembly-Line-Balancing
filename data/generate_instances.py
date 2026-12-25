import json
import random
import os
random.seed(42)

# ── Scenario ──────────────────────────────────────────────────────────────────
# Factory: PCB (printed circuit board) assembly line
# Product: Industrial control board
# Cycle time: 180 seconds  (= 1 board every 3 min → 160 boards per 8-hour shift)
# Equipment types: A = Soldering station, B = Testing rig, C = General bench
# Skill levels: 1 = Standard operator, 2 = Technician
# Ergonomic load: 1 (light) to 5 (heavy), max 12 points per workstation
# ──────────────────────────────────────────────────────────────────────────────

CYCLE_TIME = 180          # seconds  (default for benchmark instances)
MAX_ERGONOMIC = 12        # max ergonomic load per workstation (default)
MAX_TASKS_PER_STATION = 8 # max tasks per workstation (default)

# Task name pool — realistic PCB assembly operations
TASK_NAME_POOL = [
    "Apply solder paste",
    "Place CPU component",
    "Place memory chip",
    "Place resistor bank A",
    "Place resistor bank B",
    "Place capacitor row A",
    "Place capacitor row B",
    "Place power connector",
    "Place USB connector",
    "Place HDMI connector",
    "Place cooling fan",
    "Place heat sink",
    "Reflow soldering",
    "Wave soldering",
    "Manual solder joint A",
    "Manual solder joint B",
    "Manual solder joint C",
    "Visual inspection A",
    "Visual inspection B",
    "Automated optical inspection",
    "Functional test A",
    "Functional test B",
    "Functional test C",
    "Voltage stress test",
    "Temperature stress test",
    "Signal integrity test",
    "Flash firmware",
    "Calibrate sensors",
    "Calibrate clock module",
    "Apply thermal paste",
    "Attach heat shield",
    "Attach back cover",
    "Attach front panel",
    "Screw assembly A",
    "Screw assembly B",
    "Apply serial number label",
    "Apply CE certification label",
    "Apply barcode label",
    "Package board in antistatic bag",
    "Place board in box",
    "Seal box",
    "Print shipping label",
    "Attach warranty card",
    "Final weight check",
    "Final dimension check",
    "Record in production log",
    "Quality sign-off",
    "Transfer to dispatch area",
    "Load to pallet",
    "Wrap pallet",
    "Photograph finished board",
    "Upload test results to system",
    "Clean workstation A",
    "Clean workstation B",
    "Check solder paste expiry",
    "Verify component lot numbers",
    "Update bill of materials",
    "Check component polarity",
    "Inspect PCB for warping",
    "Inspect solder joints under microscope",
    "Measure board resistance",
    "Check voltage levels",
    "Run diagnostic software",
    "Burn-in test",
    "Moisture sensitivity check",
    "ESD protection check",
    "Torque check on screws",
    "Apply conformal coating",
    "Cure conformal coating",
    "X-ray solder joint inspection",
]


def get_equipment(task_name):
    """Assign equipment type based on task name keywords."""
    soldering_keywords = ["solder", "reflow", "wave", "paste", "joint", "coating", "cure"]
    testing_keywords   = ["test", "inspect", "calibrate", "diagnostic", "measure",
                          "voltage", "signal", "burn", "moisture", "x-ray", "resistance",
                          "flash", "firmware", "optical"]
    for kw in soldering_keywords:
        if kw in task_name.lower():
            return "A"
    for kw in testing_keywords:
        if kw in task_name.lower():
            return "B"
    return "C"


def get_skill(equipment_type):
    """Technician (skill 2) required for testing rig; standard operator otherwise."""
    return 2 if equipment_type == "B" else 1


def get_duration(equipment_type):
    """Realistic duration ranges per equipment type (seconds)."""
    if equipment_type == "A":
        return random.randint(20, 90)   # soldering: moderate time
    elif equipment_type == "B":
        return random.randint(30, 120)  # testing: longer time
    else:
        return random.randint(10, 60)   # general: shorter time


def get_ergonomic(equipment_type):
    """Ergonomic load score based on task type."""
    if equipment_type == "A":
        return random.randint(2, 4)   # soldering is moderately demanding
    elif equipment_type == "B":
        return random.randint(1, 2)   # testing is less physical
    else:
        return random.randint(1, 3)   # general varies


def build_tasks(n):
    """Build a list of n tasks with realistic attributes."""
    if n <= len(TASK_NAME_POOL):
        names = random.sample(TASK_NAME_POOL, n)
    else:
        base  = random.sample(TASK_NAME_POOL, len(TASK_NAME_POOL))
        extra = [TASK_NAME_POOL[i % len(TASK_NAME_POOL)] + f" {i//len(TASK_NAME_POOL)+1}"
                 for i in range(n - len(TASK_NAME_POOL))]
        names = base + extra
    tasks = []
    for i, name in enumerate(names):
        eq   = get_equipment(name)
        skill = get_skill(eq)
        tasks.append({
            "task_id":        i + 1,
            "task_name":      name,
            "duration_sec":   get_duration(eq),
            "equipment_type": eq,
            "skill_required": skill,
            "ergonomic_load": get_ergonomic(eq),
        })
    return tasks


def build_precedence(tasks):
    """
    Build a realistic precedence graph.
    Rules:
      - Solder paste (A) before component placement (C)
      - Component placement (C) before soldering (A)
      - Soldering (A) before testing (B)
      - Testing (B) before packaging/labelling (C at end)
    We enforce a layered approach to avoid cycles.
    """
    n = len(tasks)
    edges = []
    seen  = set()

    # Split tasks into 4 layers by index position
    quarter = max(1, n // 4)
    layers  = [
        [t["task_id"] for t in tasks[:quarter]],
        [t["task_id"] for t in tasks[quarter:2*quarter]],
        [t["task_id"] for t in tasks[2*quarter:3*quarter]],
        [t["task_id"] for t in tasks[3*quarter:]],
    ]

    # Connect consecutive layers
    for layer_idx in range(len(layers) - 1):
        src_layer = layers[layer_idx]
        dst_layer = layers[layer_idx + 1]
        # Each task in src connects to 1-2 tasks in the next layer
        for src in src_layer:
            num_connections = random.randint(1, min(2, len(dst_layer)))
            targets = random.sample(dst_layer, num_connections)
            for dst in targets:
                pair = (src, dst)
                if pair not in seen:
                    edges.append({"predecessor_id": src, "successor_id": dst})
                    seen.add(pair)

    # Add a few extra cross-layer edges (but never backwards)
    extra = max(2, n // 8)
    for _ in range(extra):
        src_layer_idx = random.randint(0, len(layers) - 2)
        dst_layer_idx = random.randint(src_layer_idx + 1, len(layers) - 1)
        src = random.choice(layers[src_layer_idx])
        dst = random.choice(layers[dst_layer_idx])
        pair = (src, dst)
        if pair not in seen:
            edges.append({"predecessor_id": src, "successor_id": dst})
            seen.add(pair)

    return edges


def build_workstations(equipment_types_needed):
    """
    Build workstation list. Each workstation has one equipment type.
    We create enough stations to cover all equipment types needed.
    Upper bound = number of tasks (worst case: 1 task per station).
    """
    stations = []
    # Cycle through equipment types A, B, C repeatedly
    eq_cycle = ["A", "B", "C"]
    for i in range(len(equipment_types_needed)):
        stations.append({
            "station_id":     i + 1,
            "equipment_type": eq_cycle[i % 3],
        })
    return stations


def plausibility_checks(tasks, edges, instance_name, cycle_time):
    """Run and print plausibility checks for the generated instance."""
    print(f"\n── Plausibility Checks: {instance_name} ──")

    # 1. Duration range
    durations = [t["duration_sec"] for t in tasks]
    print(f"  Durations   : min={min(durations)}s  max={max(durations)}s  "
          f"avg={sum(durations)/len(durations):.1f}s  ✅" if 5 <= min(durations) and max(durations) <= 180
          else "  Durations   : OUT OF RANGE ❌")

    # 2. No task exceeds cycle time alone
    over_ct = [t for t in tasks if t["duration_sec"] > cycle_time]
    print(f"  Tasks > CT  : {len(over_ct)} (should be 0) "
          + ("✅" if len(over_ct) == 0 else "❌"))

    # 3. Ergonomic range
    ergo = [t["ergonomic_load"] for t in tasks]
    print(f"  Ergonomic   : min={min(ergo)}  max={max(ergo)}  (valid range 1-5) "
          + ("✅" if min(ergo) >= 1 and max(ergo) <= 5 else "❌"))

    # 4. Equipment types valid
    eq_types = set(t["equipment_type"] for t in tasks)
    print(f"  Equipment   : {sorted(eq_types)} (valid: A, B, C) "
          + ("✅" if eq_types.issubset({"A", "B", "C"}) else "❌"))

    # 5. Skill levels valid
    skills = set(t["skill_required"] for t in tasks)
    print(f"  Skills      : {sorted(skills)} (valid: 1, 2) "
          + ("✅" if skills.issubset({1, 2}) else "❌"))

    # 6. No self-loops in precedence
    self_loops = [e for e in edges if e["predecessor_id"] == e["successor_id"]]
    print(f"  Self-loops  : {len(self_loops)} (should be 0) "
          + ("✅" if len(self_loops) == 0 else "❌"))

    # 7. Precedence IDs exist
    task_ids = set(t["task_id"] for t in tasks)
    bad_edges = [e for e in edges
                 if e["predecessor_id"] not in task_ids
                 or e["successor_id"]   not in task_ids]
    print(f"  Bad edges   : {len(bad_edges)} (should be 0) "
          + ("✅" if len(bad_edges) == 0 else "❌"))

    print(f"  Tasks total : {len(tasks)}")
    print(f"  Edges total : {len(edges)}")
    print(f"  Cycle time  : {cycle_time}s")


def generate_instance(n_tasks, instance_name,
                      cycle_time=CYCLE_TIME,
                      max_ergonomic=MAX_ERGONOMIC,
                      max_tasks_per_station=MAX_TASKS_PER_STATION,
                      seed=None):
    """
    Generate a complete ALBP instance and save it as JSON.

    Parameters
    ----------
    n_tasks : int
        Number of tasks to generate (e.g., 20, 40, 70, 100).
    instance_name : str
        Name for this instance (e.g., "small", "medium", "large", "xlarge").
    cycle_time : int, optional
        Target cycle time in seconds. Defaults to CYCLE_TIME (180).
    max_ergonomic : int, optional
        Maximum ergonomic load per workstation. Defaults to MAX_ERGONOMIC (12).
    max_tasks_per_station : int, optional
        Maximum tasks per workstation. Defaults to MAX_TASKS_PER_STATION (8).
    seed : int or None, optional
        If provided, re-seeds the random generator before this instance.
        If None (default), uses whatever random stream is already in progress,
        which matches the original benchmark behavior (seed 42 set at module load).

    Returns
    -------
    dict : the complete instance data (also saved to JSON file).
    """
    # Optional re-seeding. By default (seed=None) we do NOT reset the RNG,
    # which preserves the original benchmark behavior.
    if seed is not None:
        random.seed(seed)

    tasks  = build_tasks(n_tasks)
    edges  = build_precedence(tasks)
    eq_needed = [t["equipment_type"] for t in tasks]
    stations  = build_workstations(eq_needed)

    instance = {
        "instance_name":         instance_name,
        "cycle_time":            cycle_time,
        "max_ergonomic_load":    max_ergonomic,
        "max_tasks_per_station": max_tasks_per_station,
        "num_tasks":             n_tasks,
        "tasks":                 tasks,
        "precedence":            edges,
        "workstations":          stations,
    }

    plausibility_checks(tasks, edges, instance_name, cycle_time)

    # Save to data/ folder (the folder this file lives in)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    filepath   = os.path.join(script_dir, f"instance_{instance_name}.json")
    with open(filepath, "w") as f:
        json.dump(instance, f, indent=2)
    print(f"  Saved → {filepath}")
    return instance


# ── Generate all four benchmark instances ─────────────────────────────────────
if __name__ == "__main__":
    print("Generating Assembly Line Balancing instances...")
    generate_instance(20, "small")
    generate_instance(40, "medium")
    generate_instance(70, "large")
    generate_instance(100, "xlarge")
    print("\nAll instances generated successfully!")
