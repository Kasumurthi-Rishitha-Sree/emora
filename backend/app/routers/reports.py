from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.ratelimit import limiter
from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.services import insights as insights_service
from app.services.audit import audit
from app.services.report_pdf import build_pdf

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/pdf")
def pdf_report(days: int = Query(30, ge=1, le=365), user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    limiter.check(f"pdf:{user.id}", limit=20, window_seconds=3600)
    data = insights_service.compute(db, user, days)
    try:
        content = build_pdf(user, data)
    except Exception:  # noqa: BLE001
        raise APIError(500, "pdf_failed", "The PDF report could not be generated. Please try again.")
    audit(db, user.id, "report_downloaded", days=days)
    db.commit()
    name = f"emora-report-{datetime.now(timezone.utc):%Y-%m-%d}.pdf"
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
