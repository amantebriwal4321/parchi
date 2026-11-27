"""Turn OCR rows or typed text into structured medicines.

Amazon Comprehend Medical finds the medication entities and their dose,
frequency and duration. A hand curated brand table maps Indian brand names
to salts, and a few regexes read Indian prescription shorthand (1-0-1, BD,
TDS, AC, PC) and bill prices. No general purpose LLM in the loop.
"""
import json
import os
import re

import boto3

CM_REGION = os.environ.get("COMPREHEND_MEDICAL_REGION", "us-east-1")
_cm = None
_BR = None

FORM_WORDS = {
    "tab": "tablet", "tabs": "tablet", "tablet": "tablet", "tablets": "tablet",
    "cap": "capsule", "caps": "capsule", "capsule": "capsule", "capsules": "capsule",
    "syp": "syrup", "syr": "syrup", "syrup": "syrup", "susp": "syrup", "suspension": "syrup",
    "inj": "injection", "injection": "injection", "oint": "cream", "cream": "cream", "gel": "cream",
    "drops": "drops", "drop": "drops", "inhaler": "inhaler",
}
FREQ = {"od": (1, 0, 0), "bd": (1, 0, 1), "bid": (1, 0, 1), "tds": (1, 1, 1), "tid": (1, 1, 1),
        "qid": (1, 1, 2), "hs": (0, 0, 1), "once": (1, 0, 0), "twice": (1, 0, 1), "thrice": (1, 1, 1)}
SHORT = {"d", "gp", "lc", "sp", "am", "h", "cv", "dsr", "ls", "av", "p", "xr", "sr"}
NOISE = re.compile(r"^(dr\.?|patient|name|age|sex|date|reg|mob|phone|ph|address|addr|gstin|invoice|bill no|total|grand|net|cgst|sgst|gst|amount in|thank|signature|diagnosis|dx|c/o|advice|rx$)", re.I)


def cm():
    global _cm
    if _cm is None:
        _cm = boto3.client("comprehendmedical", region_name=CM_REGION)
    return _cm


def brands():
    global _BR
    if _BR is None:
        with open(os.path.join(os.path.dirname(__file__), "data", "brands.json")) as f:
            _BR = json.load(f)
    return _BR


def _clean(line):
    s = line.lower()
    s = re.sub(r"^\s*(\d+[\.\)]|[-*•])\s*", "", s)
    s = re.sub(r"^\s*rx[:\s]+", "", s)
    words = s.split()
    form = None
    if words and words[0].strip(".") in FORM_WORDS:
        form = FORM_WORDS[words[0].strip(".")]
        words = words[1:]
    return " ".join(words), form


def lookup_brand(text):
    """Longest brand key that starts the line. Returns (brand, salts) or None."""
    s = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    s = " ".join(s.split())
    b = brands()
    best = None
    for key, salts in b["combo"].items():
        if (s + " ").startswith(key + " ") and (not best or len(key) > len(best[0])):
            best = (key, [{"name": n, "strength": st} for n, st in salts])
    if best:
        return best
    first = s.split(" ", 1)[0] if s else ""
    if first in b["single"]:
        name, default = b["single"][first]
        unit = re.sub(r"[\d.\s]", "", default) or "mg"
        m = re.match(rf"{first}\s+(\d+(?:\.\d+)?)\s*(mg|mcg|g|iu)?\b", s)
        strength = f"{m.group(1)} {m.group(2) or unit}" if m else default
        return first, [{"name": name, "strength": strength}]
    return None


def parse_dose(text):
    t = text.lower().replace("½", "0.5")
    dose = None
    m = re.search(r"\b(\d(?:\.5)?)\s*[-–x]\s*(\d(?:\.5)?)\s*[-–x]\s*(\d(?:\.5)?)\b", t)
    if m:
        a, b, c = (float(x) for x in m.groups())
        dose = {"morning": a, "afternoon": b, "night": c}
    else:
        for k, v in FREQ.items():
            if re.search(rf"\b{k}\b", t):
                dose = dict(zip(("morning", "afternoon", "night"), v))
                break
    if re.search(r"\bsos\b|when needed|if needed", t):
        dose = None
    food = None
    if re.search(r"\bac\b|before (food|meal|breakfast)|empty stomach", t):
        food = "before"
    elif re.search(r"\bpc\b|after (food|meal|breakfast|lunch|dinner)", t):
        food = "after"
    days = None
    m = re.search(r"(?:x|for|×)?\s*(\d{1,3})\s*(days?|d\b)", t)
    if m:
        days = int(m.group(1))
    else:
        m = re.search(r"(\d{1,2})\s*(weeks?|wks?|months?|mon)\b", t)
        if m:
            days = int(m.group(1)) * (7 if m.group(2).startswith("w") else 30)
    return dose, food, days


def parse_price(text):
    """Bill rows end with qty, rate, amount. Strip photos say MRP Rs 33 and 15 tablets."""
    t = text.lower()
    nums = re.findall(r"(?<![\w.])(\d+(?:\.\d{1,2})?)(?![\w.])", t)
    m = re.search(r"m\.?r\.?p\.?[^\d]{0,12}(\d+(?:\.\d{1,2})?)", t)
    units = re.search(r"(\d+)\s*(tablets|capsules|tabs|caps)\b", t)
    if m and units:
        return float(m.group(1)), int(units.group(1))
    if len(nums) >= 3 and "." in nums[-1] and "." in nums[-2] and "." not in nums[-3]:
        qty, rate, amount = (float(x) for x in nums[-3:])
        if qty == int(qty) and 0 < qty <= 200 and abs(qty * rate - amount) <= max(1.0, 0.03 * amount):
            return amount, int(qty)
    return None, None


def extract(rows, kind):
    """rows: list of text lines (OCR rows or typed lines)."""
    rows = [r for r in (x.strip() for x in rows) if r and not NOISE.match(r)]
    text = "\n".join(rows)[:9000]
    ents = []
    try:
        ents = [e for e in cm().detect_entities_v2(Text=text)["Entities"] if e["Category"] == "MEDICATION"]
    except Exception as e:  # noqa: BLE001
        print("comprehend medical failed", repr(e))
    # map entity offsets to the row they sit in
    starts, pos = [], 0
    for r in rows:
        starts.append(pos)
        pos += len(r) + 1
    by_row = {}
    for e in ents:
        idx = max(i for i, s in enumerate(starts) if s <= e["BeginOffset"])
        by_row.setdefault(idx, []).append(e)

    items = []
    for i, row in enumerate(rows):
        body, form = _clean(row)
        hit = lookup_brand(body)
        row_ents = by_row.get(i, [])
        if not hit and not row_ents:
            continue
        attrs = {}
        for e in row_ents:
            for a in e.get("Attributes", []):
                attrs.setdefault(a["Type"], a["Text"])
            if not form and "FORM" in attrs:
                form = FORM_WORDS.get(attrs["FORM"].lower().strip("."), None)
        dose, food, days = parse_dose(row)
        paid, units = parse_price(row)
        if hit:
            brand, salts = hit
            brand = " ".join(w.upper() if w in SHORT else w.capitalize() for w in brand.split())
            conf = "high"
        else:
            e = max(row_ents, key=lambda x: x["Score"])
            name = e["Text"]
            strength = attrs.get("STRENGTH") or attrs.get("DOSAGE")
            if strength and not re.search(r"[a-z%]", strength.lower()):
                strength += " mg"
            if strength and not re.search(r"\d", strength):
                strength = None
            brand = name.title() if e["Type"] == "BRAND_NAME" else None
            salts = [{"name": name, "strength": strength}]
            conf = "medium" if e["Type"] == "GENERIC_NAME" and e["Score"] > 0.7 else "low"
        items.append({
            "as_written": row, "brand": brand, "salts": salts, "form": form,
            "dose": dose, "food": food, "days": days, "units_bought": units, "price_paid": paid,
            "confidence": conf,
            "entity_score": round(max((e["Score"] for e in row_ents), default=0), 2),
        })
    # one medicine printed twice (strip shows brand and generic) -> keep the first
    seen, merged = {}, []
    for it in items:
        key = tuple(sorted((x["name"].lower().split()[0], re.sub(r"\s", "", (x.get("strength") or "").lower())) for x in it["salts"]))
        if key in seen:
            prev = seen[key]
            for f in ("dose", "food", "days", "units_bought", "price_paid", "form"):
                prev[f] = prev[f] or it[f]
            continue
        seen[key] = it
        merged.append(it)
    items = merged
    # strip or box photo: MRP and pack size sit on their own rows
    if kind != "typed" and len(items) == 1 and not items[0]["price_paid"]:
        low = text.lower()
        m = re.search(r"m\.?\s?r\.?\s?p\.?[^\d]{0,12}(\d+(?:\.\d{1,2})?)", low)
        u = re.search(r"\b(\d{1,3})\s*(tablets|capsules|tabs|caps)\b", low)
        if m and u:
            items[0]["price_paid"], items[0]["units_bought"] = float(m.group(1)), int(u.group(1))
    doc = "typed_list" if kind == "typed" else ("pharmacy_bill" if sum(1 for x in items if x["price_paid"]) >= max(1, len(items) // 2) else "prescription")
    if kind != "typed" and re.search(r"m\.?r\.?p", text.lower()) and len(items) <= 1:
        doc = "medicine_strip"
    return {"doc_type": doc, "items": items, "entities": len(ents)}
