"""
generate_products.py  —  Multi-product catalog for Part II (Mixed-Model Sequencing)

What this file does (two jobs):

  JOB 1 — Build and save data/products.json
      Defines 10 PCB product types, each with three multipliers (one per
      equipment type: A, B, C).  A multiplier of 1.30 means that product's
      tasks at an A-station take 30 % longer than the Standard board.

  JOB 2 — Patch every instance_*.json with weighted durations
      For Part I (long-term line design) the professor said "you just aggregate
      it, you just combine it all".  Thomopoulos (1967) formalises this: replace
      each task's single-product duration with the demand-weighted average across
      all product types.

      For each task i:
          weighted_duration[i] = sum over products p of
                                     (demand_fraction_p  *  baseline[i]  *  mult_{eq[i],p})

      With equal 10 % demand fractions this simplifies to:
          weighted_duration[i] = baseline[i]  *  (average multiplier for equipment type of task i)

      After patching the instance JSON the fields look like this:
          "duration_sec_original" : 45      <- original single-product baseline (for Part II)
          "weighted_duration_sec" : 47.2    <- demand-weighted average
          "duration_sec"          : 47.2    <- OVERWRITTEN so Part I MILP/RPW pick it up
                                              without any code change in milp_model.py
                                              or rpw_heuristic.py

Reference:
    Thomopoulos, N. T. (1967). Line balancing-sequencing for mixed-model assembly.
    Management Science, 14(2), B59-B75.
"""

import json
import os
import random


# ─────────────────────────────────────────────────────────────────────────────
# Product catalog definition
#
# Each row: (product_code, display_name, A_range, B_range, C_range)
# A_range = (lo, hi) for the Equipment-A multiplier drawn from Uniform[lo, hi].
# If lo == hi the multiplier is fixed (no randomness).
#
# Industrial justification for the ranges:
#   PCB-STD  : the reference product — all multipliers fixed at 1.00.
#   PCB-HPW  : extra copper layers and larger components -> heavier soldering (A up).
#   PCB-CMP  : miniaturised layout -> shorter soldering and assembly (A, C down).
#   PCB-IO   : many I/O connectors -> more bench assembly time (C up).
#   PCB-HTP  : high-temp solder paste and extended reflow -> A up; extra burn-in -> B up.
#   PCB-LOW  : fewer components, cheaper paste -> A down; reduced testing -> B down.
#   PCB-MAR  : marine conformal coating + corrosion checks -> very high A.
#   PCB-AER  : aerospace certification testing suite -> very high B.
#   PCB-MED  : medical-grade traceability and inspection -> high B.
#   PCB-OEM  : custom variant; range spans standard ± 20 % for all types.
# ─────────────────────────────────────────────────────────────────────────────
PRODUCT_CATALOG = [
    # code       name                   A range          B range          C range
    ("PCB-STD", "Standard Industrial",  (1.00, 1.00),   (1.00, 1.00),   (1.00, 1.00)),
    ("PCB-HPW", "High-Power Variant",   (1.25, 1.40),   (1.05, 1.15),   (1.00, 1.10)),
    ("PCB-CMP", "Compact Variant",      (0.75, 0.90),   (0.90, 1.00),   (0.80, 0.95)),
    ("PCB-IO",  "Extended I/O",         (1.05, 1.15),   (1.00, 1.10),   (1.20, 1.35)),
    ("PCB-HTP", "High-Temperature",     (1.10, 1.20),   (1.25, 1.40),   (1.05, 1.15)),
    ("PCB-LOW", "Low-Cost Variant",     (0.90, 1.00),   (0.65, 0.80),   (0.85, 0.95)),
    ("PCB-MAR", "Marine-Grade",         (1.30, 1.50),   (1.10, 1.20),   (1.00, 1.10)),
    ("PCB-AER", "Aerospace-Certified",  (1.05, 1.15),   (1.40, 1.60),   (1.15, 1.30)),
    ("PCB-MED", "Medical-Grade",        (1.05, 1.15),   (1.30, 1.50),   (1.10, 1.20)),
    ("PCB-OEM", "Custom OEM",           (1.00, 1.20),   (1.00, 1.20),   (1.00, 1.20)),
]

# Long-term demand share: 10 % each (balanced baseline — professor's "aggregate" assumption)
DEMAND_FRACTION_LONGTERM = 0.10


# ─────────────────────────────────────────────────────────────────────────────
# Step 1 — Generate multipliers
# ─────────────────────────────────────────────────────────────────────────────

def generate_multipliers():
    """
    Draw one random multiplier per (product, equipment type) pair.

    The seed is fixed to 42 inside this function so results are always
    reproducible, regardless of when or how many times this module is imported.

    Returns
    -------
    list of dict, one dict per product with keys:
        code, name, mult_A, mult_B, mult_C, demand_fraction_longterm
    """
    # Seed here (not at module level) so importing this module never
    # accidentally resets the random state of the calling script.
    random.seed(42)

    products = []
    for code, name, (a_lo, a_hi), (b_lo, b_hi), (c_lo, c_hi) in PRODUCT_CATALOG:

        # For PCB-STD the range is (1.00, 1.00) so this always gives 1.00.
        mult_A = round(random.uniform(a_lo, a_hi), 4)
        mult_B = round(random.uniform(b_lo, b_hi), 4)
        mult_C = round(random.uniform(c_lo, c_hi), 4)

        products.append({
            "code":                     code,
            "name":                     name,
            "mult_A":                   mult_A,
            "mult_B":                   mult_B,
            "mult_C":                   mult_C,
            "demand_fraction_longterm": DEMAND_FRACTION_LONGTERM,
        })

    return products


# ─────────────────────────────────────────────────────────────────────────────
# Step 2 — Weighted-average duration (Thomopoulos 1967 aggregation)
# ─────────────────────────────────────────────────────────────────────────────

def compute_weighted_duration(baseline_sec, equipment_type, products):
    """
    Demand-weighted average duration for one task across 10 product types.

    Formula:
        weighted_duration = sum_p  demand_fraction_p * baseline_sec * mult_{eq_type, p}

    With equal 10 % fractions this is simply:
        baseline_sec * (average multiplier for this equipment type)

    Parameters
    ----------
    baseline_sec : int or float
        Original single-product task duration from generate_instances.py.
    equipment_type : str
        'A', 'B', or 'C'  (drives which multiplier column is used).
    products : list of dict
        Product catalog as returned by generate_multipliers().

    Returns
    -------
    float : weighted average duration in seconds, rounded to 2 decimal places.
    """
    total = 0.0
    for p in products:
        fraction = p["demand_fraction_longterm"]      # 0.10 for all 10 products
        mult     = p[f"mult_{equipment_type}"]        # mult_A, mult_B, or mult_C
        total   += fraction * baseline_sec * mult
    return round(total, 2)


# ─────────────────────────────────────────────────────────────────────────────
# Step 3 — Patch an instance JSON
# ─────────────────────────────────────────────────────────────────────────────

def patch_instance_json(filepath, products):
    """
    Add weighted-duration fields to every task in one instance JSON file.

    Fields added/changed per task:
        "duration_sec_original"  saved copy of the original baseline (for Part II).
        "weighted_duration_sec"  demand-weighted average (new, informational).
        "duration_sec"           OVERWRITTEN with weighted_duration_sec so that
                                 milp_model.py and rpw_heuristic.py read the
                                 multi-product average without any code changes.

    Top-level field added:
        "products"  the full 10-product catalog (for Part II convenience).

    Parameters
    ----------
    filepath : str  —  full path to the instance_*.json file.
    products : list of dict  —  output of generate_multipliers().
    """
    with open(filepath, "r") as f:
        data = json.load(f)

    for task in data["tasks"]:
        baseline = task["duration_sec"]
        eq_type  = task["equipment_type"]

        w_dur = compute_weighted_duration(baseline, eq_type, products)

        task["duration_sec_original"] = baseline   # preserve for Part II
        task["weighted_duration_sec"] = w_dur      # informational field
        task["duration_sec"]          = w_dur      # overwrite so MILP/RPW use it

    # Embed the product catalog at the top level for Part II convenience.
    data["products"] = products

    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)

    print(f"  Patched  ->  {filepath}")


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def generate_products(instance_names=None):
    """
    Generate products.json and patch all benchmark instance JSONs.

    This is called by run_engine.py immediately after generate_instances so that
    the Part I MILP and RPW heuristic automatically receive weighted durations.

    Parameters
    ----------
    instance_names : list of str or None
        Which instance files to patch.  Defaults to the four benchmark sizes.

    Returns
    -------
    list of dict : the 10 product records (same as what is written to products.json).
    """
    if instance_names is None:
        instance_names = ["small", "medium", "large", "xlarge"]

    script_dir = os.path.dirname(os.path.abspath(__file__))

    print("\n" + "=" * 60)
    print("  GENERATE PRODUCTS — 10-Product PCB Catalog")
    print("=" * 60)

    # ── Draw multipliers ──────────────────────────────────────────────────────
    products = generate_multipliers()

    print("\n  Product multipliers  (Equipment A / B / C):")
    print(f"  {'Code':<10}  {'Name':<24}  {'mult_A':>7}  {'mult_B':>7}  {'mult_C':>7}")
    print(f"  {'-'*60}")
    for p in products:
        print(f"  {p['code']:<10}  {p['name']:<24}  "
              f"{p['mult_A']:>7.4f}  {p['mult_B']:>7.4f}  {p['mult_C']:>7.4f}")

    # ── Save products.json ────────────────────────────────────────────────────
    products_path = os.path.join(script_dir, "products.json")
    with open(products_path, "w") as f:
        json.dump({"products": products}, f, indent=2)
    print(f"\n  Saved    ->  {products_path}")

    # ── Patch instance JSONs ──────────────────────────────────────────────────
    print("\n  Patching instance JSONs with demand-weighted durations...")
    for name in instance_names:
        filepath = os.path.join(script_dir, f"instance_{name}.json")
        if os.path.exists(filepath):
            patch_instance_json(filepath, products)
        else:
            print(f"  WARNING: {filepath} not found — skipping")

    # ── Plausibility check on weighted durations ──────────────────────────────
    sample_path = os.path.join(script_dir, "instance_medium.json")
    if os.path.exists(sample_path):
        with open(sample_path, "r") as f:
            data = json.load(f)
        orig   = [t["duration_sec_original"]  for t in data["tasks"]]
        wdurs  = [t["weighted_duration_sec"]  for t in data["tasks"]]

        print(f"\n  Plausibility check (medium instance, {len(orig)} tasks):")
        print(f"    Original duration  : "
              f"min={min(orig):.0f}s  max={max(orig):.0f}s  "
              f"avg={sum(orig)/len(orig):.1f}s")
        print(f"    Weighted duration  : "
              f"min={min(wdurs):.1f}s  max={max(wdurs):.1f}s  "
              f"avg={sum(wdurs)/len(wdurs):.1f}s")

        # Compute average multiplier per equipment type for reporting
        for eq in ["A", "B", "C"]:
            avg_m = sum(p[f"mult_{eq}"] * p["demand_fraction_longterm"]
                        for p in products)
            print(f"    Avg mult for Eq-{eq}  : {avg_m:.4f}  "
                  f"(weighted avg of 10 products)")

    print("\n  Products generated successfully!")
    return products


# ─────────────────────────────────────────────────────────────────────────────
# Run standalone
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Standalone use: generate instances first if they do not exist yet,
    # then patch them.  Normally run_engine.py orchestrates this order.
    import sys
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, script_dir)

    instances_missing = any(
        not os.path.exists(os.path.join(script_dir, f"instance_{n}.json"))
        for n in ["small", "medium", "large", "xlarge"]
    )
    if instances_missing:
        print("Some instance JSONs are missing — running generate_instances first...")
        from generate_instances import generate_instance
        for name, n in [("small", 20), ("medium", 40), ("large", 70), ("xlarge", 100)]:
            generate_instance(n, name)

    generate_products()
