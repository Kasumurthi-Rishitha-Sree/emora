"""Professional-support discovery using OpenStreetMap data (free, no API key).

Primary source: the Overpass API (tries several public servers).
Fallback: OpenStreetMap's Nominatim search, a separate service, used only when every
Overpass server fails. Overpass servers are run by volunteers and are often overloaded.

Only real results are returned. Missing fields stay null; nothing is invented.
OpenStreetMap coverage of clinics varies by area."""

import math
import re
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


def bbox(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """(south, west, north, east) square around the point; the exact radius is applied afterwards."""
    dlat = radius_km / 111.32
    dlng = radius_km / (111.32 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lng - dlng, lat + dlat, lng + dlng


def _query(lat: float, lng: float, radius_m: int, kind: str = "all") -> str:
    # A bounding-box filter is much cheaper for Overpass than around:, and plain key=value
    # filters (no regex) keep it fast. Results outside the circle are dropped in search().
    s, w, n, e = bbox(lat, lng, radius_m / 1000)
    box = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    body = "\n".join(f"  nwr{f}({box});" for f in KINDS[kind])
    return f"[out:json][timeout:25];\n(\n{body}\n);\nout center tags 300;"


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


USER_AGENT = "EMORA/2.0 (student wellness app; https://github.com/Kasumurthi-Rishitha-Sree/emora)"
OVERPASS_BUDGET_SECONDS = 30.0  # stop trying Overpass servers after this, then use the fallback


def _endpoints() -> list[str]:
    s = get_settings()
    urls = [u.strip() for u in (s.overpass_urls or s.overpass_url).split(",") if u.strip()]
    return urls or [s.overpass_url]


def _snippet(r: httpx.Response) -> str:
    ctype = (r.headers.get("content-type") or "unknown").split(";")[0]
    text = re.sub(r"<[^>]+>", " ", r.text[:400])
    text = re.sub(r"\s+", " ", text).strip()[:60]
    return f"{ctype}{': ' + repr(text) if text else ''}"


def _fetch_with_failover(query: str) -> dict:
    """Try each Overpass server in turn; raise PlacesError listing what each one did."""
    s = get_settings()
    errors: list[str] = []
    started = time.monotonic()
    for url in _endpoints():
        host = httpx.URL(url).host
        left = OVERPASS_BUDGET_SECONDS - (time.monotonic() - started)
        if left < 3:
            errors.append(f"{host}: skipped (time budget used)")
            continue
        try:
            r = httpx.post(url, data={"data": query}, timeout=min(s.support_search_timeout_seconds, left),
                           headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        except httpx.HTTPError as exc:
            errors.append(f"{host}: {type(exc).__name__}")
            continue
        if r.status_code != 200:
            errors.append(f"{host}: HTTP {r.status_code}")
            continue
        try:
            data = r.json()
        except ValueError:
            errors.append(f"{host}: invalid response ({_snippet(r)})")
            continue
        if not isinstance(data, dict) or "elements" not in data:
            errors.append(f"{host}: invalid response (no elements)")
            continue
        return data
    raise PlacesError("Map data services did not respond (" + "; ".join(errors) + ").")


# --- Fallback: Nominatim (a different OpenStreetMap service) ---------------------------------
NOMINATIM_TERMS = {
    "hospitals": ["hospital"],
    "mental_health": ["psychiatrist", "psychiatric", "psychologist", "counselling", "mental health"],
    "all": ["hospital", "clinic", "psychiatrist", "psychologist", "counselling"],
}
NOMINATIM_BUDGET_SECONDS = 25.0
_MH_WORDS = ("psychiatr", "psycholog", "psychotherap", "counsel", "mental health", "de-addiction", "deaddiction")


def _nominatim_fetch(term: str, box: tuple[float, float, float, float]) -> list[dict]:
    s = get_settings()
    south, west, north, east = box
    r = httpx.get(s.nominatim_url, timeout=8.0, headers={"User-Agent": USER_AGENT}, params={
        "q": term, "format": "jsonv2", "limit": 40, "bounded": 1, "viewbox": f"{west},{north},{east},{south}",
        "extratags": 1, "addressdetails": 1,
    })
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, list):
        raise ValueError("unexpected response")
    return data


def _nominatim_to_element(item: dict) -> dict | None:
    """Turn a Nominatim result into the same shape as an Overpass element so one parser handles both."""
    osm_type = {"node": "node", "way": "way", "relation": "relation", "N": "node", "W": "way", "R": "relation"}
    try:
        lat, lon = float(item["lat"]), float(item["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    tags = dict(item.get("extratags") or {})
    cls, typ = item.get("category") or item.get("class"), item.get("type")
    if cls and typ:
        tags.setdefault(cls, typ)
    name = item.get("name") or (item.get("namedetails") or {}).get("name")
    if name:
        tags["name"] = name
    a = item.get("address") or {}
    for src, dst in (("house_number", "addr:housenumber"), ("road", "addr:street"), ("suburb", "addr:suburb"),
                     ("city", "addr:city"), ("town", "addr:city"), ("postcode", "addr:postcode")):
        if a.get(src):
            tags.setdefault(dst, a[src])
    return {"type": osm_type.get(item.get("osm_type"), "node"), "id": item.get("osm_id"), "lat": lat, "lon": lon,
            "tags": tags}


def _is_health(tags: dict) -> bool:
    name = (tags.get("name") or "").lower()
    return bool(tags.get("healthcare") or tags.get("amenity") in {"hospital", "clinic", "doctors"}
                or any(w in name for w in _MH_WORDS))


def _fetch_nominatim(lat: float, lng: float, radius_km: float, kind: str, fetch=None) -> dict:
    box = bbox(lat, lng, radius_km)
    fetch = fetch or _nominatim_fetch
    elements: list[dict] = []
    errors: list[str] = []
    started = time.monotonic()
    for i, term in enumerate(NOMINATIM_TERMS[kind]):
        if time.monotonic() - started > NOMINATIM_BUDGET_SECONDS:
            break
        if i and fetch is _nominatim_fetch:
            time.sleep(1.0)  # Nominatim's usage policy: at most one request per second
        try:
            items = fetch(term, box)
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"{term}: {type(exc).__name__}")
            continue
        for item in items:
            el = _nominatim_to_element(item)
            if not el:
                continue
            name = (el["tags"].get("name") or "").lower()
            # a name match on a mental-health word counts as a mental-health service
            if not el["tags"].get("healthcare") and any(w in name for w in _MH_WORDS[:4]):
                el["tags"]["healthcare"] = next(
                    (v for w, v in (("psychiatr", "psychiatrist"), ("psycholog", "psychologist"),
                                    ("psychotherap", "psychotherapist"), ("counsel", "counselling")) if w in name))
            if kind == "hospitals" and el["tags"].get("amenity") != "hospital" and el["tags"].get("healthcare") != "hospital":
                continue
            if _is_health(el["tags"]):
                elements.append(el)
    if errors and len(errors) == len(NOMINATIM_TERMS[kind]):
        raise PlacesError("backup map search failed (" + "; ".join(errors) + ")")
    return {"elements": elements}


def search_detailed(lat: float, lng: float, radius_km: float, kind: str = "all", fetch=None,
                    fallback_fetch=None) -> tuple[list[dict], str]:
    """Returns (results, source). Nearest first, only within radius_km, at most 60."""
    if kind not in KINDS:
        kind = "all"
    key = (round(lat, 3), round(lng, 3), radius_km, kind)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        data = (fetch or _fetch_with_failover)(_query(lat, lng, int(radius_km * 1000), kind))
        source = "OpenStreetMap (Overpass API)"
    except PlacesError as primary:
        try:
            data = _fetch_nominatim(lat, lng, radius_km, kind, fetch=fallback_fetch)
        except PlacesError as backup:
            raise PlacesError(f"{primary} Also, the {backup}.") from backup
        source = "OpenStreetMap (Nominatim search; backup because Overpass was unavailable)"
    results = [p for p in parse_elements(data.get("elements", []), lat, lng) if p["distance_km"] <= radius_km + 0.05]
    out = (results[:60], source)
    with _cache_lock:
        _cache[key] = (time.time(), out)
    return out


def search(lat: float, lng: float, radius_km: float, kind: str = "all", fetch=None, fallback_fetch=None) -> list[dict]:
    return search_detailed(lat, lng, radius_km, kind, fetch=fetch, fallback_fetch=fallback_fetch)[0]
