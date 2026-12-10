"""Stress Evaluator V2: a separate, independent component.

No validated stress model exists yet, so /evaluate answers 503 with
"Stress evaluation not available" and nothing is stored. No stress number is
ever derived from emotion predictions or produced by Gemini."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import StressAssessment, User
from app.services.model_registry import STRESS_UNAVAILABLE, stress_slot

router = APIRouter(prefix="/api/stress", tags=["stress"])


class StressIn(BaseModel):
    inputs: dict


@router.get("/status")
def status(_: User = Depends(get_current_user)):
    return stress_slot.status().as_dict()


@router.post("/evaluate", status_code=201)
def evaluate(body: StressIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    adapter = stress_slot.get()
    if adapter is None:
        raise APIError(503, "stress_model_unavailable", STRESS_UNAVAILABLE)
    required = list(getattr(adapter, "required_inputs", []))
    missing = [k for k in required if k not in body.inputs]
    if missing:
        raise APIError(422, "missing_inputs", f"Missing required inputs: {', '.join(missing)}", {"missing": missing})
    try:
        output = adapter.evaluate(body.inputs)
    except Exception:  # noqa: BLE001
        raise APIError(500, "stress_inference_failed", "Stress evaluation failed. Nothing was saved.")
    rec = StressAssessment(user_id=user.id, output=output,
                           model_version=f"{getattr(adapter, 'name', 'stress')}-{getattr(adapter, 'version', '?')}",
                           warnings=output.get("warnings") if isinstance(output, dict) else None)
    db.add(rec)
    db.commit()
    return {"id": rec.id, "output": rec.output, "model_version": rec.model_version, "created_at": iso(rec.created_at),
            "source": "ml_model"}


@router.get("/history")
def history(limit: int = Query(50, ge=1, le=500), user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    rows = db.scalars(select(StressAssessment).where(StressAssessment.user_id == user.id)
                      .order_by(StressAssessment.created_at.desc()).limit(limit)).all()
    return {"status": stress_slot.status().as_dict(),
            "items": [{"id": r.id, "output": r.output, "model_version": r.model_version,
                       "created_at": iso(r.created_at)} for r in rows]}
