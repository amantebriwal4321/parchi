import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import extract  # noqa: E402
import geo  # noqa: E402
import matcher  # noqa: E402


def m(name, strength, form="tablet"):
    return matcher.match([{"name": name, "strength": strength}], form)


def test_exact_single_salt():
    r = m("Paracetamol", "650 mg")
    assert r[0]["match"] == "exact" and "650" in r[0]["name"]


def test_strength_must_match_for_exact():
    r = m("Telmisartan", "80 mg")
    assert all(not (x["match"] == "exact" and "40" in x["name"]) for x in r)


def test_combo_is_not_single():
    r = matcher.match([{"name": "Pantoprazole", "strength": "40 mg"}, {"name": "Domperidone", "strength": "30 mg"}], "capsule")
    assert r[0]["match"] == "exact" and "Domperidone" in r[0]["name"]
    single = m("Pantoprazole", "40 mg")
    assert "Domperidone" not in single[0]["name"]


def test_spelling_variants():
    assert m("Amoxicillin", "500 mg", "capsule")
    assert m("Cetirizine", "10 mg")[0]["salts"]


def test_brand_lookup():
    assert extract.lookup_brand("dolo 650 1-0-1")[1][0]["name"] == "Paracetamol"
    assert len(extract.lookup_brand("pan d 1-0-0")[1]) == 2
    assert extract.lookup_brand("telma 80")[1][0]["strength"] == "80 mg"
    assert extract.lookup_brand("augmentin 625")[1][1]["name"] == "Clavulanic acid"


def test_dose_shorthand():
    d, food, days = extract.parse_dose("Tab X 1-0-1 PC x 5 days")
    assert d == {"morning": 1, "afternoon": 0, "night": 1} and food == "after" and days == 5
    d, food, days = extract.parse_dose("Cap Y BD AC for 2 weeks")
    assert d["night"] == 1 and food == "before" and days == 14
    assert extract.parse_dose("Tab Z SOS")[0] is None


def test_bill_row_price():
    assert extract.parse_price("Telma 40 Tab 30 8.95 268.50") == (268.5, 30)
    assert extract.parse_price("Tab Glycomet GP 1 1-0-1 PC x30 days") == (None, None)


def test_geohash_neighbours_cover_point():
    cells = geo.neighbours(12.97, 77.59)
    assert geo.encode(12.97, 77.59) in cells and len(cells) == 9
    assert 2 < geo.km(12.97, 77.59, 13.0, 77.62) < 5
