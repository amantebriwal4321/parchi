"""Parchi API. One Lambda behind an API Gateway HTTP API, reached at /api through an Amplify rewrite."""
import base64
import json
import os
import re
import secrets
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

import geo
import extract
import matcher

REGION = os.environ.get("AWS_REGION", "ap-south-1")
textract = boto3.client("textract", region_name=REGION)
translate = boto3.client("translate", region_name=REGION)
polly = boto3.client("polly", region_name=REGION)
ddb = boto3.resource("dynamodb", region_name=REGION)
KENDRAS = ddb.Table(os.environ.get("KENDRAS_TABLE", "parchi-kendras"))
SCANS = ddb.Table(os.environ.get("SCANS_TABLE", "parchi-scans"))

LANGS = {"en": "English", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil", "te": "Telugu",
         "mr": "Marathi", "bn": "Bengali", "gu": "Gujarati", "ml": "Malayalam", "pa": "Punjabi"}
VOICE = {"en": ("Kajal", "en-IN"), "hi": ("Kajal", "hi-IN")}
PRICE_DATE = "Nov 2026"


def _resp(code, body):
    return {
        "statusCode": code,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body, default=_dec),
    }


def _dec(o):
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError


def _num(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


# ---------- OCR ----------

def ocr(image_bytes):
    """Textract lines, stitched back into visual rows so bill columns stay together."""
    out = textract.detect_document_text(Document={"Bytes": image_bytes})
    lines = [b for b in out.get("Blocks", []) if b["BlockType"] == "LINE"]
    def mid(b):
        g = b["Geometry"]["BoundingBox"]
        return g["Top"] + g["Height"] / 2
    lines.sort(key=mid)
    rows, cur, cur_mid, cur_h = [], [], None, 0
    for b in lines:
        h = b["Geometry"]["BoundingBox"]["Height"]
        if cur and abs(mid(b) - cur_mid) <= max(cur_h, h) * 0.5:
            cur.append(b)
        else:
            if cur:
                rows.append(cur)
            cur, cur_mid, cur_h = [b], mid(b), h
    if cur:
        rows.append(cur)
    texts = [" ".join(x["Text"] for x in sorted(r, key=lambda x: x["Geometry"]["BoundingBox"]["Left"])) for r in rows]
    conf = round(sum(b["Confidence"] for b in lines) / len(lines), 1) if lines else 0
    hand = sum(1 for b in out.get("Blocks", []) if b["BlockType"] == "WORD" and b.get("TextType") == "HANDWRITING")
    return texts, conf, len(lines), hand


# ---------- core ----------

def _units_needed(dose, days):
    if not dose or not days:
        return None
    per_day = sum(int(_num(dose.get(k)) or 0) for k in ("morning", "afternoon", "night"))
    return per_day * int(days) if per_day else None


def _when(dose, food):
    if not dose:
        return None
    parts = []
    for k, label in (("morning", "morning"), ("afternoon", "afternoon"), ("night", "night")):
        n = int(_num(dose.get(k)) or 0)
        if n:
            parts.append(f"{n} in the {label}" if k != "night" else f"{n} at night")
    if not parts:
        return None
    s = ", ".join(parts)
    if food in ("before", "after", "with"):
        s += f", {food} food"
    return s


def build(parsed, source):
    items = []
    total_brand, total_ja, comparable = 0.0, 0.0, 0
    for raw in parsed.get("items", [])[:15]:
        salts = [s for s in raw.get("salts") or [] if s.get("name")]
        if not salts:
            continue
        matches = matcher.match(salts, raw.get("form"))
        best = matches[0] if matches else None
        units_bought = _num(raw.get("units_bought"))
        paid = _num(raw.get("price_paid"))
        brand_unit = round(paid / units_bought, 2) if paid and units_bought else None
        need = _units_needed(raw.get("dose"), _num(raw.get("days")))
        row = {
            "as_written": raw.get("as_written"),
            "brand": raw.get("brand"),
            "salts": salts,
            "form": raw.get("form"),
            "when": _when(raw.get("dose"), raw.get("food")),
            "days": raw.get("days"),
            "units_needed": need,
            "brand_unit_price": brand_unit,
            "confidence": raw.get("confidence", "medium"),
            "generic": best,
            "alternatives": matches[1:],
        }
        if best and best.get("per_unit") and brand_unit:
            qty = need or units_bought
            b, j = brand_unit * qty, best["per_unit"] * qty
            row["compare"] = {"units": qty, "brand": round(b, 2), "generic": round(j, 2),
                              "saved": round(b - j, 2), "pct": round(100 * (b - j) / b) if b else 0}
            total_brand += b
            total_ja += j
            comparable += 1
        items.append(row)
    found = sum(1 for i in items if i["generic"])
    totals = None
    if comparable:
        totals = {"brand": round(total_brand, 2), "generic": round(total_ja, 2),
                  "saved": round(total_brand - total_ja, 2),
                  "pct": round(100 * (total_brand - total_ja) / total_brand) if total_brand else 0,
                  "lines": comparable}
    return {"doc_type": parsed.get("doc_type", "unknown"), "items": items, "found": found,
            "totals": totals, "source": source, "prices_as_of": PRICE_DATE}


def pack_words(g):
    m = re.match(r"\s*(\d+)\s*'?s\s*$", g.get("pack") or "", re.I)
    if m:
        kind = {"capsule": "capsules"}.get(g.get("form"), "tablets")
        return f"{m.group(1)} {kind}"
    return g.get("pack") or "one pack"


def summary_text(result):
    n = len(result["items"])
    if not n:
        return "I could not read any medicine on this. Try a sharper photo in good light."
    lines = [f"I found {n} medicine{'s' if n > 1 else ''}."]
    for i, it in enumerate(result["items"], 1):
        name = " plus ".join(f"{s['name']} {s.get('strength') or ''}".strip() for s in it["salts"])
        s = f"{i}. {it.get('brand') or name}"
        if it.get("brand"):
            s += f", which is {name}"
        s += "."
        if it.get("when"):
            s += f" Take {it['when']}"
            s += f" for {it['days']} days." if it.get("days") else "."
        g = it.get("generic")
        if g:
            s += f" At Jan Aushadhi it costs {g['mrp']:g} rupees for {pack_words(g)}."
        else:
            s += " Not on the Jan Aushadhi list, so ask your chemist."
        lines.append(s)
    t = result.get("totals")
    if t and t["saved"] > 0:
        lines.append(f"Buying generics saves about {t['saved']:.0f} rupees, that is {t['pct']} percent.")
    lines.append("Show this to your doctor or pharmacist before you switch.")
    return " ".join(lines)


def localise(text, lang):
    if lang == "en" or lang not in LANGS:
        return text
    try:
        return translate.translate_text(Text=text, SourceLanguageCode="en", TargetLanguageCode=lang)["TranslatedText"]
    except Exception:
        return text


def save(result):
    rid = secrets.token_urlsafe(6)
    item = json.loads(json.dumps({"id": rid, "ttl": int(time.time()) + 7 * 86400, "result": result}), parse_float=Decimal)
    try:
        SCANS.put_item(Item=item)
        return rid
    except Exception:
        return None


def finish(parsed, source, lang):
    result = build(parsed, source)
    en = summary_text(result)
    result["summary"] = {"en": en, "lang": lang, "text": localise(en, lang)}
    result["id"] = save(result)
    return result


# ---------- routes ----------

def r_scan(body):
    b64 = body.get("image") or ""
    if "," in b64[:100]:
        b64 = b64.split(",", 1)[1]
    try:
        img = base64.b64decode(b64)
    except Exception:
        return _resp(400, {"error": "image must be base64"})
    if not img or len(img) > 5_000_000:
        return _resp(400, {"error": "send a JPEG or PNG under 5 MB"})
    t0 = time.time()
    rows, conf, nlines, hand = ocr(img)
    t1 = time.time()
    if not rows:
        return _resp(422, {"error": "No text found. Try a sharper photo."})
    parsed = extract.extract(rows, "photo")
    t2 = time.time()
    res = finish(parsed, {"kind": "photo", "ocr_confidence": conf, "lines": nlines,
                          "handwritten_words": hand, "entities": parsed.get("entities", 0),
                          "ms": {"textract": int((t1 - t0) * 1000), "comprehend_medical": int((t2 - t1) * 1000)},
                          "ocr_text": "\n".join(rows)[:3000]}, body.get("lang", "en"))
    return _resp(200, res)


def r_parse(body):
    text = (body.get("text") or "").strip()
    if not text:
        return _resp(400, {"error": "text is empty"})
    t0 = time.time()
    rows = [r for r in re.split(r"[\n,;]+", text[:2000]) if r.strip()]
    parsed = extract.extract(rows, "typed")
    res = finish(parsed, {"kind": "typed", "entities": parsed.get("entities", 0),
                          "ms": {"comprehend_medical": int((time.time() - t0) * 1000)}}, body.get("lang", "en"))
    return _resp(200, res)


def r_search(qs):
    q = (qs.get("q") or "").strip()
    return _resp(200, {"q": q, "results": matcher.search_text(q) if q else []})


def r_speak(body):
    text = (body.get("text") or "")[:2800]
    lang = body.get("lang", "en")
    if lang not in VOICE:
        return _resp(400, {"error": "voice is available in English and Hindi"})
    voice, code = VOICE[lang]
    out = polly.synthesize_speech(Text=text, VoiceId=voice, Engine="neural", LanguageCode=code, OutputFormat="mp3")
    audio = out["AudioStream"].read()
    return _resp(200, {"audio": "data:audio/mpeg;base64," + base64.b64encode(audio).decode(), "voice": voice})


def r_translate(body):
    lang = body.get("lang", "en")
    return _resp(200, {"lang": lang, "text": localise((body.get("text") or "")[:4000], lang)})


def r_kendras(qs):
    lat, lon, pin = _num(qs.get("lat")), _num(qs.get("lon")), (qs.get("pin") or "").strip()
    found = []
    if pin and re.fullmatch(r"\d{6}", pin):
        found = KENDRAS.query(IndexName="pin", KeyConditionExpression=Key("pin").eq(pin))["Items"]
        if found and not lat:
            # centre of the pincode = mean of its Kendras, so distances are not all zero
            lat = sum(float(k["lat"]) for k in found) / len(found)
            lon = sum(float(k["lon"]) for k in found) / len(found)
    if lat and lon:
        for cell in geo.neighbours(lat, lon, 4):
            found += KENDRAS.query(KeyConditionExpression=Key("gh").eq(cell))["Items"]
    seen, out = set(), []
    for k in found:
        if k["code"] in seen:
            continue
        seen.add(k["code"])
        d = geo.km(lat, lon, float(k["lat"]), float(k["lon"])) if lat and lon else None
        out.append({"code": k["code"], "address": k.get("address"), "district": k.get("district"),
                    "state": k.get("state"), "pin": k.get("pin"), "phone": k.get("phone"),
                    "lat": float(k["lat"]), "lon": float(k["lon"]), "km": round(d, 1) if d is not None else None})
    out.sort(key=lambda k: k["km"] if k["km"] is not None else 9e9)
    return _resp(200, {"kendras": out[:6], "searched": {"lat": lat, "lon": lon, "pin": pin or None}})


def r_result(rid):
    got = SCANS.get_item(Key={"id": rid}).get("Item")
    if not got:
        return _resp(404, {"error": "This link expired. Results are kept for 7 days."})
    return _resp(200, got["result"])


def handler(event, _ctx):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    path = path[4:] if path.startswith("/api") else path
    qs = event.get("queryStringParameters") or {}
    body = {}
    if event.get("body"):
        raw = event["body"]
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode()
        try:
            body = json.loads(raw)
        except ValueError:
            return _resp(400, {"error": "body must be JSON"})
    try:
        if path in ("/health", "/"):
            return _resp(200, {"ok": True, "catalog": len(matcher.load_catalog()), "prices_as_of": PRICE_DATE, "region": REGION})
        if path == "/scan" and method == "POST":
            return r_scan(body)
        if path == "/parse" and method == "POST":
            return r_parse(body)
        if path == "/search":
            return r_search(qs)
        if path == "/speak" and method == "POST":
            return r_speak(body)
        if path == "/translate" and method == "POST":
            return r_translate(body)
        if path == "/kendras":
            return r_kendras(qs)
        if path.startswith("/r/"):
            return r_result(path[3:])
        return _resp(404, {"error": "not found"})
    except Exception as e:  # noqa: BLE001
        print("ERROR", path, repr(e))
        return _resp(500, {"error": "Something broke on our side. Try again.", "detail": str(e)[:200]})
