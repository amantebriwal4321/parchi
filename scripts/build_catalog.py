"""Build backend/data/catalog.json from the Jan Aushadhi monthly price list CSV."""
import csv, json, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from matcher import salt_tokens, strengths, detect_form

src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "ja_prices_nov2026.csv")
out = os.path.join(os.path.dirname(__file__), "..", "backend", "data", "catalog.json")

def units(pack):
    m = re.match(r"\s*(\d+)\s*'?s", pack or "", re.I)
    if m:
        return int(m.group(1)), "unit"
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(ml|g|gm)", pack or "", re.I)
    if m:
        return float(m.group(1)), m.group(2).lower().replace("gm", "g")
    return 1, "pack"

items = []
with open(src) as f:
    for r in csv.DictReader(f):
        try:
            mrp = float(r["mrp_rupees"] or "")
        except (ValueError, TypeError):
            continue
        n, u = units(r["pack"])
        items.append({
            "code": r["drug_code"],
            "name": r["medicine"].strip(),
            "group": r["group"].strip(),
            "pack": r["pack"].strip(),
            "units": n,
            "unit_kind": u,
            "mrp": mrp,
            "per_unit": round(mrp / n, 2) if u == "unit" and n else None,
            "salts": sorted(set(salt_tokens(r["medicine"]))),
            "strengths": strengths(r["medicine"]),
            "form": detect_form(r["medicine"]),
        })
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w") as f:
    json.dump(items, f, separators=(",", ":"))
print(len(items), "items ->", out)
