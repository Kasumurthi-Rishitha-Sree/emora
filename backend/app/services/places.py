"""Professional-support discovery using OpenStreetMap data via the Overpass API
(the provider the original project already used; free, no API key).

Only real results are returned. Missing fields stay null; nothing is invented.
OpenStreetMap coverage of clinics varies by area."""

import math
import threading
import time

import httpx

from app.core.config import get_settings

MENTAL_HEALTH = {"psychotherapist", "psychiatrist", "psychologist", "counselling", "psychiatry"}


class PlacesError(Exception):
    pass


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


MENTAL_FILTERS = [
    '["healthcare"="psychotherapist"]', '["healthcare"="psychiatrist"]', '["healthcare"="psychologist"]',
    '["healthcare"="counselling"]', '["healthcare:speciality"="psychiatry"]',
    '["healthcare:speciality"="psychotherapy"]', '["healthcare:speciality"="psychology"]',
]
HOSPITAL_FILTERS = ['["amenity"="hospital"]', '["healthcare"="hospital"]']
CLINIC_FILTERS = ['["amenity"="clinic"]', '["amenity"="doctors"]', '["healthcare"="clinic"]', '["healthcare"="doctor"]']
KINDS = {
    "all": MENTAL_FILTERS + HOSPITAL_FILTERS + CLINIC_FILTERS,
    "mental_health": MENTAL_FILTERS,
    "hospitals": HOSPITAL_FILTERS,
}


def _query(lat: float, lng: float, radius_m: int, kind: str = "all") -> str:
    # plain key=value filters (no regex) keep Overpass fast enough for a phone-sized search
    around = f"around:{radius_m},{lat:.6f},{lng:.6f}"
    body = "\n".join(f"  nwr{f}({around});" for f in KINDS[kind])
    return f"[out:json][timeout:20];\n(\n{body}\n);\nout center tags 150;"


def _category(tags: dict) -> tuple[str, bool]:
    hc = tags.get("healthcare", "")
    spec = tags.get("healthcare:speciality", "")
    if hc in MENTAL_HEALTH or any(s in spec for s in ("psychiatry", "psychotherapy", "psychology")):
        label = {"psychiatrist": "Psychiatrist", "psychotherapist": "Psychotherapist", "psychologist": "Psychologist",
                 "counselling": "Counselling"}.get(hc, "Mental health service")
        return label, True
    amenity = tags.get("amenity", "")
    return {"hospital": "Hospital", "clinic": "Clinic", "doctors": "Doctor"}.get(amenity, "Healthcare"), False


def parse_elements(elements: list[dict], lat: float, lng: float) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple] = set()
    for el in elements:
        tags = el.get("tags") or {}
        name = tags.get("name") or tags.get("name:en")
        plat = el.get("lat", (el.get("center") or {}).get("lat"))
        plng = el.get("lon", (el.get("center") or {}).get("lon"))
        if not name or plat is None or plng is None:
            continue
        key = (name.lower(), round(plat, 4), round(plng, 4))
        if key in seen:
            continue
        seen.add(key)
        category, mh = _category(tags)
        addr = ", ".join(p for p in [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb"),
                                     tags.get("addr:city"), tags.get("addr:postcode")] if p) or tags.get("addr:full")
        out.append({
            "id": f"{el.get('type', 'node')}/{el.get('id')}",
            "name": name, "category": category, "mental_health_specific": mh,
            "address": addr or None,
            "phone": tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile"),
            "website": tags.get("website") or tags.get("contact:website"),
            "opening_hours": tags.get("opening_hours"),
            "lat": plat, "lng": plng,
            "distance_km": round(haversine_km(lat, lng, plat, plng), 2),
            "map_url": f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id')}",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={plat},{plng}",
        })
    out.sort(key=lambda p: p["distance_km"])  # nearest first; mental-health places are badged in the UI
    return out


_cache: dict[tuple, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()
CACHE_SECONDS = 600


def _endpoints() -> list[str]:
    s = get_settings()
    urls = [u.strip() for u in (s.overpass_urls or s.overpass_url).split(",") if u.strip()]
    return urls or [s.overpass_url]


def _fetch_with_failover(query: str) -> dict:
    """Overpass servers are run by volunteers and are sometimes overloaded: try each mirror in turn."""
    s = get_settings()
    errors: list[str] = []
    for url in _endpoints():
        try:
            r = httpx.post(url, data={"data": query}, timeout=s.support_search_timeout_seconds,
                           headers={"User-Agent": "EMORA/2.0 (wellness app; support search)"})
        except httpx.HTTPError as exc:
            errors.append(f"{httpx.URL(url).host}: {type(exc).__name__}")
            continue
        if r.status_code != 200:
            errors.append(f"{httpx.URL(url).host}: HTTP {r.status_code}")
            continue
        try:
            return r.json()
        except ValueError:
            errors.append(f"{httpx.URL(url).host}: invalid response")
    raise PlacesError("Map data services did not respond (" + "; ".join(errors) + ").")


def search(lat: float, lng: float, radius_km: float, kind: str = "all", fetch=None) -> list[dict]:
    if kind not in KINDS:
        kind = "all"
    key = (round(lat, 3), round(lng, 3), radius_km, kind)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    data = (fetch or _fetch_with_failover)(_query(lat, lng, int(radius_km * 1000), kind))
    results = [p for p in parse_elements(data.get("elements", []), lat, lng) if p["distance_km"] <= radius_km + 0.05]
    with _cache_lock:
        _cache[key] = (time.time(), results[:60])
    return results[:60]
