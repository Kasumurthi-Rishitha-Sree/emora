"""PHQ-9 and GAD-7 check-ups (screening-v1).

Standard, free-to-use questionnaires (Kroenke, Spitzer & Williams; developed with an educational grant from Pfizer,
no permission needed to use). They are SCREENING tools, not a diagnosis; the app says so on every result.
Scoring: each answer 0-3. PHQ-9 0-4 minimal, 5-9 mild, 10-14 moderate, 15-19 moderately severe, 20-27 severe.
GAD-7 0-4 minimal, 5-9 mild, 10-14 moderate, 15-21 severe.
PHQ-9 question 9 (thoughts of being better off dead or of self-harm) answered above "Not at all" always shows
crisis resources at once, whatever the total score.
"""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import APIError
from app.core.timeutil import iso
from app.db import get_db
from app.deps import get_current_user
from app.models import ScreeningResult, User
from app.services.safety import CRISIS_RESOURCES

router = APIRouter(prefix="/api/screening", tags=["screening"])

STEM = "Over the last 2 weeks, how often have you been bothered by any of the following problems?"
OPTIONS = ["Not at all", "Several days", "More than half the days", "Nearly every day"]
QUESTIONS = {
    "phq9": [
        "Little interest or pleasure in doing things",
        "Feeling down, depressed, or hopeless",
        "Trouble falling or staying asleep, or sleeping too much",
        "Feeling tired or having little energy",
        "Poor appetite or overeating",
        "Feeling bad about yourself, or that you are a failure or have let yourself or your family down",
        "Trouble concentrating on things, such as reading the newspaper or watching television",
        "Moving or speaking so slowly that other people could have noticed? Or the opposite, being so fidgety or "
        "restless that you have been moving around a lot more than usual",
        "Thoughts that you would be better off dead or of hurting yourself in some way",
    ],
    "gad7": [
        "Feeling nervous, anxious or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it is hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid as if something awful might happen",
    ],
}
NAMES = {"phq9": "PHQ-9 (low mood)", "gad7": "GAD-7 (anxiety)"}
BANDS = {
    "phq9": [(4, "minimal"), (9, "mild"), (14, "moderate"), (19, "moderately severe"), (27, "severe")],
    "gad7": [(4, "minimal"), (9, "mild"), (14, "moderate"), (21, "severe")],
}
ADVICE = {
    "minimal": "Your answers suggest few symptoms right now. Keep doing what helps you.",
    "mild": "Your answers suggest mild symptoms. Small daily steps, talking to someone you trust, and checking again in two weeks can help.",
    "moderate": "Your answers suggest moderate symptoms. Talking to a counsellor or doctor is a good next step; Tele-MANAS (14416) is free.",
    "moderately severe": "Your answers suggest fairly strong symptoms. Please talk to a doctor or counsellor soon; Tele-MANAS (14416) is free, any time.",
    "severe": "Your answers suggest strong symptoms. Please reach out to a doctor or counsellor as soon as you can, and call Tele-MANAS (14416) for support now.",
}
DISCLAIMER = "This is a screening questionnaire, not a diagnosis. Only a qualified professional can diagnose."


class AnswersIn(BaseModel):
    answers: list[int] = Field(min_length=7, max_length=9)


def severity(kind: str, score: int) -> str:
    return next(label for top, label in BANDS[kind] if score <= top)


@router.get("/{kind}")
def questionnaire(kind: Literal["phq9", "gad7"], user: User = Depends(get_current_user)):
    return {"kind": kind, "name": NAMES[kind], "stem": STEM, "options": OPTIONS, "questions": QUESTIONS[kind],
            "disclaimer": DISCLAIMER}


@router.post("/{kind}", status_code=201)
def submit(kind: Literal["phq9", "gad7"], body: AnswersIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    if len(body.answers) != len(QUESTIONS[kind]) or any(a not in (0, 1, 2, 3) for a in body.answers):
        raise APIError(422, "bad_answers", "Please answer every question.")
    score = sum(body.answers)
    sev = severity(kind, score)
    r = ScreeningResult(user_id=user.id, kind=kind, answers=body.answers, score=score, severity=sev)
    db.add(r)
    db.commit()
    urgent = kind == "phq9" and body.answers[8] > 0
    return {"id": r.id, "kind": kind, "name": NAMES[kind], "score": score, "max": 3 * len(QUESTIONS[kind]),
            "severity": sev, "advice": ADVICE[sev], "disclaimer": DISCLAIMER,
            "urgent": urgent, "resources": CRISIS_RESOURCES if urgent or sev in ("moderately severe", "severe") else None}


@router.get("")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ScreeningResult).where(ScreeningResult.user_id == user.id)
                      .order_by(ScreeningResult.created_at)).all()
    return {"items": [{"kind": r.kind, "score": r.score, "severity": r.severity, "created_at": iso(r.created_at)}
                      for r in rows], "disclaimer": DISCLAIMER}
