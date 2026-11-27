"""Tiny geohash + haversine, enough for nearest-Kendra lookups."""
import math

_B32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def encode(lat, lon, precision=4):
    lat_r, lon_r = [-90.0, 90.0], [-180.0, 180.0]
    out, bit, ch, even = [], 0, 0, True
    while len(out) < precision:
        rng, val = (lon_r, lon) if even else (lat_r, lat)
        mid = (rng[0] + rng[1]) / 2
        if val >= mid:
            ch |= 1 << (4 - bit)
            rng[0] = mid
        else:
            rng[1] = mid
        even = not even
        bit += 1
        if bit == 5:
            out.append(_B32[ch])
            bit, ch = 0, 0
    return "".join(out)


def neighbours(lat, lon, precision=4):
    """The cell plus the 8 around it, by sampling offsets the size of a cell."""
    # precision 4 cell is ~0.176 deg lat x 0.352 deg lon
    dlat, dlon = 180 / 2 ** 10, 360 / 2 ** 10
    if precision != 4:
        bits = precision * 5
        dlat, dlon = 180 / 2 ** (bits // 2), 360 / 2 ** ((bits + 1) // 2)
    cells = set()
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            cells.add(encode(lat + a * dlat, lon + b * dlon, precision))
    return sorted(cells)


def km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
