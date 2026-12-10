"""Checks each map data server used by the Support page from this computer.

Run from the backend folder:  python -m scripts.support_search_check 12.97 77.59
(latitude and longitude are optional; the default is central Bengaluru)."""

import sys
import time

import httpx

from app.core.config import get_settings
from app.services import places


def main() -> None:
    lat = float(sys.argv[1]) if len(sys.argv) > 1 else 12.9716
    lng = float(sys.argv[2]) if len(sys.argv) > 2 else 77.5946
    query = places._query(lat, lng, 5000, "hospitals")
    print(f"Testing at {lat}, {lng}, 5 km, hospitals\n")
    for url in places._endpoints():
        t = time.monotonic()
        try:
            r = httpx.post(url, data={"data": query}, timeout=30, headers={"User-Agent": places.USER_AGENT})
            dt = time.monotonic() - t
            try:
                n = len(r.json().get("elements", []))
                print(f"OK    {url}  HTTP {r.status_code}  {n} elements  {dt:.1f}s")
            except ValueError:
                print(f"BAD   {url}  HTTP {r.status_code}  not JSON ({places._snippet(r)})  {dt:.1f}s")
        except httpx.HTTPError as exc:
            print(f"FAIL  {url}  {type(exc).__name__}  {time.monotonic() - t:.1f}s")
    t = time.monotonic()
    try:
        items = places._nominatim_fetch("hospital", places.bbox(lat, lng, 5))
        print(f"OK    {get_settings().nominatim_url}  {len(items)} results  {time.monotonic() - t:.1f}s")
    except Exception as exc:  # noqa: BLE001 - diagnostic output only
        print(f"FAIL  {get_settings().nominatim_url}  {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
