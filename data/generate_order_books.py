"""
generate_order_books.py  —  Weekly order books for Part II (Mixed-Model Sequencing)

Generates 12 JSON files:  3 demand-mix scenarios  ×  4 order-book sizes.

This directly implements the professor's feedback:
  "You might have no demand at all for type 1 and 2, but 30 % in just product
   type C and 10, 10, 10, 10, 10 the rest of them.  And then how do you
   actually bring these into production?"

Three scenarios:
  balanced    —  10 % per product, matching the long-term Part I assumption.
  imbalanced  —  PCB-AER 30 %, 7 products 10 %, PCB-STD and PCB-CMP 0 %.
                 Mirrors the professor's "30 % in just one type" example.
  stressed    —  PCB-MAR 50 % (heaviest product), 50 % spread over 9 others.
                 Worst-case scenario for station overload.

Four order-book sizes (weekly production volumes):
  10, 30, 100, 200  orders.

Output files go to  data/orders/orders_{scenario}_{size}.json
"""

import json
import os


# ─────────────────────────────────────────────────────────────────────────────
# Product codes — must stay in the same order as products.json
# ─────────────────────────────────────────────────────────────────────────────
PRODUCT_CODES = [
    "PCB-STD", "PCB-HPW", "PCB-CMP", "PCB-IO",
    "PCB-HTP", "PCB-LOW", "PCB-MAR", "PCB-AER",
    "PCB-MED", "PCB-OEM",
]


# ─────────────────────────────────────────────────────────────────────────────
# Demand fraction tables
# Each must sum to exactly 1.0.
# ─────────────────────────────────────────────────────────────────────────────

# Scenario 1 — Balanced week: mirrors the Part I long-term assumption
BALANCED_FRACTIONS = {code: 0.10 for code in PRODUCT_CODES}

# Scenario 2 — Imbalanced week: aerospace surge (professor's example)
#   PCB-STD and PCB-CMP have zero orders this week.
#   PCB-AER is 30 %, the remaining 7 active products are 10 % each.
#   Total: 0.30 + 7 * 0.10 + 2 * 0.00 = 1.00  ✓
IMBALANCED_FRACTIONS = {
    "PCB-STD": 0.00,    # no standard boards this week
    "PCB-HPW": 0.10,
    "PCB-CMP": 0.00,    # no compact boards this week
    "PCB-IO":  0.10,
    "PCB-HTP": 0.10,
    "PCB-LOW": 0.10,
    "PCB-MAR": 0.10,
    "PCB-AER": 0.30,    # aerospace surge
    "PCB-MED": 0.10,
    "PCB-OEM": 0.10,
}

# Scenario 3 — Stressed week: marine-grade dominates
#   PCB-MAR is 50 %; the remaining 9 products share 50 % equally.
#   50 % / 9 = 5.555...%  — integer rounding is handled by distribute_demand().
_STRESSED_OTHER = 0.50 / 9
STRESSED_FRACTIONS = {code: _STRESSED_OTHER for code in PRODUCT_CODES}
STRESSED_FRACTIONS["PCB-MAR"] = 0.50


# ─────────────────────────────────────────────────────────────────────────────
# Integer rounding: largest-remainder method
# ─────────────────────────────────────────────────────────────────────────────

def distribute_demand(fractions, total_orders):
    """
    Convert fractional demand shares into integer order counts that sum exactly
    to total_orders.

    Uses the largest-remainder method (Hamilton's method) to handle rounding.
    This is the same method used in proportional representation systems and is
    the standard choice for OR demand modelling.

    Parameters
    ----------
    fractions : dict  {product_code: float}
        Demand share per product.  Values should sum to 1.0.
    total_orders : int
        Total number of orders in the weekly book.

    Returns
    -------
    dict  {product_code: int}  — order counts that sum to total_orders.
    """
    # Raw (non-integer) demand for each product
    raw = {code: fractions[code] * total_orders for code in PRODUCT_CODES}

    # Floor each raw value to get the minimum guaranteed orders
    floored = {code: int(raw[code]) for code in PRODUCT_CODES}

    # How many extra orders are left after flooring?
    remainder = total_orders - sum(floored.values())

    # Give the extra orders to the products with the largest fractional parts
    sorted_by_frac = sorted(
        PRODUCT_CODES,
        key=lambda code: raw[code] - floored[code],
        reverse=True
    )
    for i in range(remainder):
        floored[sorted_by_frac[i]] += 1

    return floored


# ─────────────────────────────────────────────────────────────────────────────
# Generate one order book
# ─────────────────────────────────────────────────────────────────────────────

def generate_order_book(scenario_name, fractions, size, output_dir):
    """
    Generate and save one order-book JSON.

    Parameters
    ----------
    scenario_name : str   —  "balanced", "imbalanced", or "stressed"
    fractions : dict      —  {product_code: demand fraction}
    size : int            —  total orders in this weekly book (10/30/100/200)
    output_dir : str      —  folder where the JSON is saved

    Returns
    -------
    (dict, str)  —  (order_book_data, saved_filepath)
    """
    demand = distribute_demand(fractions, size)

    # Build a flat list of product codes in naive batch order
    # (all boards of the same type together — the worst-case sequence).
    # The sequencing algorithms will reorder this list to produce better results.
    naive_order_list = []
    for code in PRODUCT_CODES:
        naive_order_list.extend([code] * demand[code])

    # Sanity checks — these should never fail with correct fractions
    assert len(naive_order_list) == size, (
        f"Bug: order list length {len(naive_order_list)} ≠ expected {size}"
    )
    assert sum(demand.values()) == size, (
        f"Bug: demand sum {sum(demand.values())} ≠ expected {size}"
    )

    order_book = {
        "scenario":         scenario_name,
        "total_orders":     size,
        "demand_fractions": fractions,            # original float fractions
        "demand":           demand,               # {product_code: integer count}
        "naive_order_list": naive_order_list,     # batch sequence (worst case baseline)
    }

    filename = f"orders_{scenario_name}_{size}.json"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w") as f:
        json.dump(order_book, f, indent=2)

    return order_book, filepath


# ─────────────────────────────────────────────────────────────────────────────
# Generate all 12 order books
# ─────────────────────────────────────────────────────────────────────────────

def generate_all_order_books():
    """
    Generate all 12 order books (3 scenarios × 4 sizes) and print a summary.

    Returns
    -------
    str  —  path to the output folder (data/orders/).
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_dir = os.path.join(script_dir, "orders")
    os.makedirs(output_dir, exist_ok=True)

    print("\n" + "=" * 60)
    print("  GENERATE ORDER BOOKS — 3 scenarios × 4 sizes")
    print("=" * 60)

    # All scenario definitions in one place
    scenarios = [
        ("balanced",   BALANCED_FRACTIONS),
        ("imbalanced", IMBALANCED_FRACTIONS),
        ("stressed",   STRESSED_FRACTIONS),
    ]
    sizes = [10, 30, 100, 200]

    print(f"\n  {'Scenario':<14}  {'Size':>5}  {'Top-3 demand'}")
    print(f"  {'-'*60}")

    for scenario_name, fractions in scenarios:
        for size in sizes:
            book, path = generate_order_book(
                scenario_name, fractions, size, output_dir
            )

            # Show top 3 products for quick readability
            top3 = sorted(
                book["demand"].items(),
                key=lambda item: item[1],
                reverse=True
            )[:3]
            top3_str = ",  ".join(f"{code}={count}" for code, count in top3)

            print(f"  {scenario_name:<14}  {size:>5}  {top3_str}")

    print(f"\n  12 order books saved to:  {output_dir}")
    return output_dir


# ─────────────────────────────────────────────────────────────────────────────
# Standalone run
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    generate_all_order_books()

    # Quick plausibility check: verify demand sums match size for every book
    script_dir = os.path.dirname(os.path.abspath(__file__))
    output_dir = os.path.join(script_dir, "orders")
    print("\n  Plausibility check — demand sums:")
    for scenario in ["balanced", "imbalanced", "stressed"]:
        for size in [10, 30, 100, 200]:
            path = os.path.join(output_dir, f"orders_{scenario}_{size}.json")
            with open(path) as f:
                book = json.load(f)
            total = sum(book["demand"].values())
            ok    = "OK" if total == size else "FAIL"
            print(f"    {scenario:<14}  {size:>5}  sum={total}  {ok}")
