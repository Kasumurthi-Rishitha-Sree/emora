from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.deps import get_current_user
from app.models import User
from app.services import places
from app.services.safety import CRISIS_RESOURCES

router = APIRouter(prefix="/api/support", tags=["support"])


@router.get("/search")
def search(lat: float = Query(ge=-90, le=90), lng: float = Query(ge=-180, le=180),
           radius_km: float = Query(5, ge=0.5, le=25),
           kind: Literal["all", "mental_health", "hospitals"] = "all", user: User = Depends(get_current_user)):
    limiter.check(f"support:{user.id}", limit=20, window_seconds=600)
    term = {"hospitals": "hospital", "mental_health": "psychiatrist"}.get(kind, "psychologist")
    search_link = f"https://www.google.com/maps/search/{term}/@{lat},{lng},13z"
    try:
        results = places.search(lat, lng, radius_km, kind)
    except places.PlacesError as exc:
        raise APIError(502, "support_search_unavailable", f"{exc} You can still search on the map.",
                       {"map_search_url": search_link, "helplines": CRISIS_RESOURCES})
    return {"results": results, "kind": kind, "radius_km": radius_km, "source": "OpenStreetMap (Overpass API)",
            "note": "Listings come from OpenStreetMap and may be incomplete or out of date. Call ahead to confirm.",
            "map_search_url": search_link, "helplines": CRISIS_RESOURCES}


@router.get("/helplines")
def helplines():
    return {"helplines": CRISIS_RESOURCES}
