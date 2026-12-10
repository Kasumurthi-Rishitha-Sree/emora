"""PDF wellness report built only from the user's stored, computed data."""

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.timeutil import safe_zone
from app.models import User


def _table(rows: list[list], widths=None) -> Table:
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0e7490")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#94a3b8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def build_pdf(user: User, data: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="EMORA wellness report", author="EMORA")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor("#0e7490"))
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#0f172a"), spaceBefore=10)
    body = ss["BodyText"]
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=colors.HexColor("#475569"))
    zone = safe_zone(user.timezone)
    now = datetime.now(zone).strftime("%d %b %Y, %H:%M %Z")
    rng = data["range"]
    suff = data["sufficiency"]
    story = [
        Paragraph("EMORA Wellness Report", h1),
        Paragraph(f"For <b>{user.display_name}</b> &middot; last {rng['days']} days &middot; generated {now}", body),
        Spacer(1, 6),
        Paragraph("Everything below is computed from your own EMORA records. Journal emotions come from an AI "
                  "interpretation, replaced by your own correction where you gave one. Assessment results describe "
                  "observable facial/voice signals only. This report is not a medical or psychological assessment.", small),
        Paragraph("Data available", h2),
        _table([["Check-ins", "Journal entries analysed", "Assessments", "Days with data"],
                [suff["checkins"], suff["journal_analyzed"], suff["assessments"], suff["days_with_data"]]]),
    ]
    if not suff["enough_for_trends"]:
        story.append(Paragraph(f"Fewer than {suff['min_days_for_trends']} days of data: trends are not shown.", small))

    story.append(Paragraph("Daily check-ins", h2))
    ci = data["checkins"]
    if ci["count"]:
        story.append(Paragraph(f"{ci['count']} check-ins. Average intensity: "
                               f"{ci['avg_intensity'] if ci['avg_intensity'] is not None else 'not recorded'} / 5.", body))
        story.append(_table([["Feeling", "Times", "Group"]] +
                            [[r["emotion"], r["count"], r["valence"]] for r in ci["emotion_frequency"][:12]]))
    else:
        story.append(Paragraph("No check-ins in this period.", body))

    story.append(Paragraph("Journal emotions (AI interpretation, your corrections applied)", h2))
    j = data["journal"]
    if j["analyzed"]:
        story.append(Paragraph(f"{j['entries_saved']} saved entries, {j['analyzed']} analysed. Your feedback: "
                               f"{j['confirmed']} confirmed, {j['corrected']} corrected, "
                               f"{j['marked_inaccurate']} marked inaccurate.", body))
        story.append(_table([["Emotion", "Times", "Group"]] +
                            [[r["emotion"], r["count"], r["valence"]] for r in j["emotion_frequency"][:12]]))
    else:
        story.append(Paragraph(f"{j['entries_saved']} saved entries; none analysed in this period.", body))

    if suff["enough_for_trends"]:
        story.append(Paragraph("Daily emotional balance", h2))
        story.append(_table([["Date", "Pleasant", "Unpleasant", "Other", "Check-ins", "Avg intensity"]] +
                            [[r["date"], r["pleasant"], r["unpleasant"], r["other"], r["checkins"],
                              r["avg_checkin_intensity"] if r["avg_checkin_intensity"] is not None else "-"]
                             for r in data["timeline"][-31:]]))

    story.append(Paragraph("Multimodal assessments", h2))
    a = data["assessments"]
    if a["completed"]:
        story.append(_table([["Date (UTC)", "Most prominent expression", "Reliability", "Modalities used"]] +
                            [[(i["date"] or "")[:16].replace("T", " "), i["dominant"] or "insufficient data",
                              i["reliability"] or "-", ", ".join(i["available_modalities"]) or "-"]
                             for i in a["items"]]))
        story.append(Paragraph(a["note"], small))
    else:
        story.append(Paragraph("No completed assessments in this period.", body))

    story.append(Paragraph("Stress evaluation", h2))
    st = data["stress"]
    if not st["available"] and not st["count"]:
        story.append(Paragraph(f"{st['message']}. No stress results exist for this period.", body))
    elif st["count"]:
        story.append(_table([["Date", "Model output", "Model version"]] +
                            [[i["date"][:16], str(i["output"])[:80], i["model_version"]] for i in st["items"]]))
    else:
        story.append(Paragraph("No stress evaluations in this period.", body))

    story.append(Paragraph("Wellness activities", h2))
    iv = data["interventions"]
    story.append(Paragraph(f"Started {iv['started']}, completed {iv['completed']}, dismissed {iv['dismissed']}, "
                           f"snoozed {iv['snoozed']}.", body))

    if data.get("association"):
        asc = data["association"]
        story.append(Paragraph("Association in your data", h2))
        story.append(Paragraph(f"{asc['description']}: {asc['with_activity']} ({asc['days_with']} days) vs "
                               f"{asc['without_activity']} ({asc['days_without']} days). {asc['caveat']}", body))
    if data["observations"]:
        story.append(Paragraph("Observations (computed)", h2))
        for o in data["observations"]:
            story.append(Paragraph(f"&bull; {o}", body))
    story.append(Spacer(1, 10))
    story.append(Paragraph("If you are in crisis in India, call 112 (emergency) or Tele-MANAS 14416 (free, 24x7).",
                           small))
    doc.build(story)
    return buf.getvalue()
