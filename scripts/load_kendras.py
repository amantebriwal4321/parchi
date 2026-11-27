"""Load the PMBJP Kendra directory into DynamoDB, keyed by geohash-4 cell."""
import csv, os, sys
from decimal import Decimal
import boto3
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import geo

table_name, src = sys.argv[1], sys.argv[2]
t = boto3.resource("dynamodb").Table(table_name)
n = skipped = 0
with t.batch_writer(overwrite_by_pkeys=["gh", "code"]) as w, open(src, newline="") as f:
    for r in csv.DictReader(f):
        try:
            lat, lon = float(r["Latitude"]), float(r["Longitude"])
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not (6 < lat < 38 and 68 < lon < 98):
            skipped += 1
            continue
        item = {"gh": geo.encode(lat, lon, 4), "code": r["Kendra_Code"].strip(),
                "lat": Decimal(str(round(lat, 6))), "lon": Decimal(str(round(lon, 6))),
                "address": " ".join((r.get("Address") or "").split())[:200],
                "district": (r.get("District_Name") or "").strip(), "state": (r.get("State_Name") or "").strip(),
                "phone": (r.get("Contact_Number") or "").strip()}
        pin = (r.get("Pin_Code") or "").strip()
        if pin.isdigit() and len(pin) == 6:
            item["pin"] = pin
        w.put_item(Item=item)
        n += 1
print("loaded", n, "skipped", skipped)
