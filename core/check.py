"""`check`: compare the local snapshot with the numbers written in the data inventory.

The inventory is a dated document and the data moves every day, so the check does not force a match:
  MATCH      same number
  DRIFT      within the tolerance (default 1%, at least 3 rows): normal daily movement
  EXPLAINED  outside the tolerance, with a known reason written in the expected-counts file
  DIFFERENT  outside the tolerance with no reason on file: look into it
Only counts are printed, never rows.
"""
import sqlite3

import yaml

from core.shop import Shop
from core.snapshot import META

EXPECTED_FILE = "inventory-counts.yaml"


def _verdict(expected, actual, tolerance_pct, note):
    if actual == expected:
        return "MATCH"
    if abs(actual - expected) <= max(3, expected * tolerance_pct / 100):
        return "DRIFT"
    return "EXPLAINED" if note else "DIFFERENT"


def run(shop: Shop):
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    spec = yaml.safe_load((shop.folder / EXPECTED_FILE).read_text())
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    meta = {r[0]: r for r in con.execute(f"SELECT table_name, row_count, pulled_at_utc FROM {META}")}
    pulled = sorted(r[2] for r in meta.values())
    print(f"Inventory dated {spec['inventory_date']}; snapshot pulled {pulled[0]} to {pulled[-1]} UTC")
    print(f"{'item':46} {'inventory':>9} {'snapshot':>9} {'diff':>7}  verdict")

    counts = {"MATCH": 0, "DRIFT": 0, "EXPLAINED": 0, "DIFFERENT": 0}
    notes = []
    items = []
    for name, item in spec["tables"].items():
        if name not in meta:
            print(f"{name:46} {'':>9} {'missing':>9}")
            counts["DIFFERENT"] += 1
            continue
        items.append((f"{name} (rows)", item, meta[name][1]))
    for item in spec.get("checks", []):
        items.append((item["name"], item, con.execute(item["sql"]).fetchone()[0]))
    for label, item, actual in items:
        expected, note = item["expected"], item.get("note")
        verdict = _verdict(expected, actual, item.get("tolerance_pct", 1), note)
        counts[verdict] += 1
        print(f"{label:46} {expected:>9} {actual:>9} {actual - expected:>+7}  {verdict}")
        if verdict in ("EXPLAINED", "DIFFERENT"):
            notes.append(f"- {label}: {note or 'no explanation on file'}")

    not_in_inventory = sorted(set(meta) - set(spec["tables"]))
    if not_in_inventory:
        print("\nPulled, but the inventory gives no row count to compare:")
        for name in not_in_inventory:
            print(f"  {name:44} {meta[name][1]:>9}")
    if notes:
        print("\nDifferences beyond daily drift:")
        print("\n".join(notes))
    print("\n" + ", ".join(f"{v} {k}" for k, v in counts.items()))
    return 1 if counts["DIFFERENT"] else 0
