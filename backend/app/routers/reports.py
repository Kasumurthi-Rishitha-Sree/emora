import logging
from datetime import datetime, timezone
from typing import Literal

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
from app.services import report_periods
from app.services.report_pdf import build_pdf

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/pdf")
def pdf_report(days: int | None = Query(None, ge=1, le=365),
               period: Literal["all", "day", "week", "month", "year"] | None = Query(
                   None, description="Readable report with charts: today / this week / this month / this year, or all four"),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limiter.check(f"pdf:{user.id}", limit=20, window_seconds=3600)
    try:
        if days is not None and period is None:  # older detailed report for a number of days
            content = build_pdf(user, insights_service.compute(db, user, days))
        else:
            keys = report_periods.ORDER if (period or "all") == "all" else [period]
            content = report_periods.build(user, [report_periods.period_data(db, user, k) for k in keys])
    except Exception:  # noqa: BLE001
        logging.getLogger("emora.reports").exception("pdf generation failed")
        raise APIError(500, "pdf_failed", "The PDF report could not be generated. Please try again.")
    audit(db, user.id, "report_downloaded", days=days, period=period or ("all" if days is None else None))
    db.commit()
    name = f"emora-report-{period or ('all' if days is None else f'{days}d')}-{datetime.now(timezone.utc):%Y-%m-%d}.pdf"
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
