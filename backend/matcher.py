"""Match a medicine (salts + strengths + form) to the Jan Aushadhi catalog.

Deterministic on purpose. The LLM only turns messy text into salts; this file
decides what counts as the same medicine, so a wrong guess shows up as a low
score instead of a confident lie.
"""
import json
import os
import re
from difflib import SequenceMatcher

FORMS = {
    "tablet": ["tablet", "tablets", "tab", "tabs"],
    "capsule": ["capsule", "capsules", "cap", "caps"],
    "syrup": ["syrup", "suspension", "oral solution", "liquid", "elixir"],
    "injection": ["injection", "inj", "vial", "ampoule"],
    "cream": ["cream", "ointment", "gel", "lotion"],
    "drops": ["drops", "drop", "eye drops", "ear drops"],
    "inhaler": ["inhaler", "rotacap", "respules", "nebuliser"],
    "powder": ["powder", "sachet", "granules"],
}

STOP = set("""
ip bp usp tablets tablet tab tabs capsules capsule cap caps injection inj syrup
suspension oral solution cream gel ointment lotion drops drop eye ear nasal and with
film coated sustained release extended prolonged modified delayed controlled sr er xr
cr mr dr od gastro resistant enteric dispersible chewable mouth dissolving uncoated
hydrochloride hcl sodium potassium calcium magnesium sulphate sulfate maleate besylate
besilate tartrate succinate fumarate citrate acetate phosphate bromide mesylate
dihydrate monohydrate trihydrate anhydrous equivalent eq per each contains of the in
w v ww wv ml mg mcg gm g iu kg vial bottle strip pack pouch sachet plain forte acid million spores
""".split())

# Same molecule, different names on Indian strips.
SYNONYMS = {
    "acetaminophen": "paracetamol",
    "pcm": "paracetamol",
    "salbutamol": "salbutamol",
    "albuterol": "salbutamol",
    "frusemide": "furosemide",
    "lignocaine": "lidocaine",
    "amoxycillin": "amoxicillin",
    "clavulanic": "clavulanate",
    "glibenclamide": "glyburide",
    "vit": "vitamin",
    "cholecalciferol": "vitamin d3",
    "methylcobalamin": "methylcobalamin",
    "pantoprazol": "pantoprazole",
    "esomeprazol": "esomeprazole",
}

STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|gm|ml|iu|%)", re.I)


def _norm_salt(word):
    w = word.lower()
    return SYNONYMS.get(w, w)


def salt_tokens(text):
    text = text.lower()
    text = re.sub(r"\(.*?\)", " ", text) if "(" in text and "lidocaine" not in text else text
    words = re.findall(r"[a-z][a-z\-]+", text)
    out = []
    for w in words:
        for part in w.split("-"):
            if len(part) > 2 and part not in STOP:
                out.append(_norm_salt(part))
    return out


def strengths(text):
    vals = []
    for num, unit in STRENGTH_RE.findall(text):
        unit = unit.lower().replace("gm", "g").replace("µg", "mcg")
        n = float(num)
        if unit == "g":
            n, unit = n * 1000, "mg"
        if unit == "mcg":
            n, unit = n / 1000, "mg"
        vals.append(f"{n:g}{unit}")
    return sorted(set(vals))


def detect_form(text):
    t = " " + text.lower() + " "
    for form, keys in FORMS.items():
        for k in keys:
            if re.search(rf"\b{re.escape(k)}\b", t):
                return form
    return None


_CATALOG = None


def load_catalog(path=None):
    global _CATALOG
    if _CATALOG is None:
        path = path or os.path.join(os.path.dirname(__file__), "data", "catalog.json")
        with open(path) as f:
            _CATALOG = json.load(f)
    return _CATALOG


def _tok_sim(a, b):
    if a == b:
        return 1.0
    if a.startswith(b) or b.startswith(a):
        return 0.9 if min(len(a), len(b)) >= 5 else 0.0
    r = SequenceMatcher(None, a, b).ratio()
    return r if r >= 0.88 else 0.0


def _coverage(query, cand):
    """How many query salts appear in the candidate (fuzzy)."""
    if not query:
        return 0.0
    hit = 0.0
    for q in query:
        hit += max((_tok_sim(q, c) for c in cand), default=0.0)
    return hit / len(query)


def score(q_salts, q_strengths, q_form, item):
    c_salts = item["salts"]
    fwd = _coverage(q_salts, c_salts)
    back = _coverage(c_salts, q_salts)
    if fwd < 0.75:
        return 0.0, "none"
    s = 0.55 * fwd + 0.25 * back
    if q_strengths:
        cs = set(item["strengths"])
        qs = set(q_strengths)
        if qs == cs:
            s += 0.15
        elif qs & cs:
            s += 0.05
        else:
            s -= 0.15
    if q_form and item.get("form"):
        s += 0.05 if q_form == item["form"] else -0.1
    exact = fwd >= 0.95 and back >= 0.95 and (not q_strengths or set(q_strengths) == set(item["strengths"]))
    if exact and q_form and item.get("form") and q_form != item["form"]:
        exact = False
    return round(max(0.0, min(1.0, s)), 3), ("exact" if exact else "close")


def match(salts, form=None, limit=3):
    """salts: list of {"name": str, "strength": str|None}."""
    q_text = " ".join(f"{s.get('name','')} {s.get('strength') or ''}" for s in salts)
    q_salts = []
    for s in salts:
        q_salts.extend(salt_tokens(s.get("name", "")))
    q_salts = sorted(set(q_salts))
    q_str = strengths(q_text)
    q_form = (form or "").lower() or None
    if q_form and q_form not in FORMS:
        q_form = detect_form(q_form)
    scored = []
    for item in load_catalog():
        sc, kind = score(q_salts, q_str, q_form, item)
        if sc > 0.45:
            scored.append((sc, kind, item))
    scored.sort(key=lambda x: (-x[0], x[2]["mrp"]))
    out = []
    for sc, kind, item in scored[:limit]:
        out.append({**item, "score": sc, "match": kind})
    return out


def search_text(q, limit=8):
    """Plain catalog search for the typed search box."""
    toks = salt_tokens(q)
    q_str = strengths(re.sub(r"\b(\d+(?:\.\d+)?)\b(?!\s*(?:mg|mcg|g|gm|ml|iu|%))", r"\1mg", q, flags=re.I))
    if not toks:
        return []
    res = []
    for item in load_catalog():
        cov = _coverage(toks, item["salts"] + salt_tokens(item["name"]))
        if cov < 0.75:
            continue
        s = cov
        if q_str:
            s += 0.5 if set(q_str) <= set(item["strengths"]) else -0.2
        s -= 0.02 * max(0, len(item["salts"]) - len(toks))
        res.append((s, item))
    res.sort(key=lambda x: (-x[0], x[1]["mrp"]))
    return [i for _, i in res[:limit]]
