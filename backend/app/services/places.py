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


def _query(lat: float, lng: float, radius_m: int) -> str:
    around = f"around:{radius_m},{lat},{lng}"
    return f"""[out:json][timeout:10];
(
  nwr["healthcare"~"^(psychotherapist|psychiatrist|psychologist|counselling)$"]({around});
  nwr["healthcare:speciality"~"psychiatry|psychotherapy|psychology"]({around});
  nwr["amenity"~"^(clinic|doctors|hospital)$"]({around});
);
out center tags 80;"""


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
    out.sort(key=lambda p: (not p["mental_health_specific"], p["distance_km"]))
    return out


_cache: dict[tuple, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()
CACHE_SECONDS = 600


def search(lat: float, lng: float, radius_km: float, fetch=None) -> list[dict]:
    key = (round(lat, 3), round(lng, 3), radius_km)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    s = get_settings()
    if fetch is None:
        def fetch(query: str) -> dict:
            try:
                r = httpx.post(s.overpass_url, data={"data": query}, timeout=s.support_search_timeout_seconds,
                               headers={"User-Agent": "EMORA/2.0 (wellness app; support search)"})
            except httpx.HTTPError as exc:
                raise PlacesError(f"Map data service unreachable ({type(exc).__name__}).") from exc
            if r.status_code != 200:
                raise PlacesError(f"Map data service returned HTTP {r.status_code}.")
            try:
                return r.json()
            except ValueError as exc:
                raise PlacesError("Map data service returned an invalid response.") from exc
    data = fetch(_query(lat, lng, int(radius_km * 1000)))
    results = parse_elements(data.get("elements", []), lat, lng)[:30]
    with _cache_lock:
        _cache[key] = (time.time(), results)
    return results
