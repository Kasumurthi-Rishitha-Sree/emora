"""Readable PDF report for today / this week / this month / this year, with charts.

Built only from the user's own stored records via insights.compute(). Plain language first,
numbers and charts second; empty periods say so instead of showing zeros.
"""

from __future__ import annotations

import io
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.timeutil import as_utc, safe_zone
from app.models import User
from app.services import insights as insights_service

PERIODS = {
    "day": ("Today", None),
    "week": ("This week", 7),
    "month": ("This month", 30),
    "year": ("This year", 365),
}
ORDER = ["day", "week", "month", "year"]

TEAL = colors.HexColor("#0e7490")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#475569")
EMOTION_COLORS = {
    "happy": "#22c55e", "joyful": "#16a34a", "content": "#4ade80", "calm": "#2dd4bf", "relieved": "#5eead4",
    "grateful": "#a3e635", "hopeful": "#84cc16", "proud": "#facc15", "excited": "#fbbf24", "loved": "#f472b6",
    "neutral": "#94a3b8", "sad": "#3b82f6", "lonely": "#6366f1", "disappointed": "#818cf8", "grieving": "#4f46e5",
    "hurt": "#a78bfa", "anxious": "#f59e0b", "worried": "#fb923c", "afraid": "#f97316", "fear": "#f97316",
    "overwhelmed": "#ef4444", "stressed": "#dc2626", "nervous": "#fdba74", "angry": "#b91c1c",
    "frustrated": "#e11d48", "irritated": "#f43f5e", "tired": "#64748b", "confused": "#c084fc",
}
FALLBACK = ["#0ea5e9", "#d946ef", "#14b8a6", "#eab308", "#8b5cf6", "#f43f5e", "#10b981", "#6366f1"]


def _color(emotion: str, i: int = 0):
    return colors.HexColor(EMOTION_COLORS.get(emotion, FALLBACK[i % len(FALLBACK)]))


def period_data(db, user: User, period: str, now: datetime | None = None) -> dict:
    zone = safe_zone(user.timezone)
    local_now = as_utc(now or datetime.now(zone)).astimezone(zone)
    title, days = PERIODS[period]
    if period == "day":
        start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        data = insights_service.compute(db, user, 1, start=start_local)
        span = local_now.strftime("%A %d %B %Y")
    else:
        data = insights_service.compute(db, user, days)
        first = (local_now - timedelta(days=days)).date()
        span = f"{first:%d %b %Y} to {local_now:%d %b %Y} (last {days} days)"
    return {"key": period, "title": title, "span": span, "data": data}


# ---------------------------------------------------------------- plain-language summary
def _all_feelings(data: dict) -> Counter:
    c: Counter = Counter()
    for r in data["checkins"]["emotion_frequency"] + data["journal"]["emotion_frequency"]:
        c[r["emotion"]] += r["count"]
    c.update(data["assessments"]["dominant_expression_frequency"])
    return c


def _valence_split(data: dict) -> tuple[int, int, int]:
    p = sum(r["pleasant"] for r in data["timeline"])
    u = sum(r["unpleasant"] for r in data["timeline"])
    o = sum(r["other"] for r in data["timeline"])
    for e, n in data["assessments"]["dominant_expression_frequency"].items():
        v = insights_service.valence(e)
        p, u, o = p + (n if v == "pleasant" else 0), u + (n if v == "unpleasant" else 0), o + (n if v == "other" else 0)
    return p, u, o


def summary_lines(sec: dict) -> list[str]:
    d = sec["data"]
    s = d["sufficiency"]
    total = s["checkins"] + s["journal_analyzed"] + s["assessments"]
    when = "today" if sec["key"] == "day" else f"in the {sec['title'].lower().replace('this ', 'last ')}"
    if not total and not d["interventions"]["completed"]:
        return [f"Nothing was recorded {when}. Check-ins, journal entries and live sessions will appear here."]
    lines = [f"You recorded {s['checkins']} check-in{'s' * (s['checkins'] != 1)}, "
             f"{d['journal']['entries_saved']} journal entr{'ies' if d['journal']['entries_saved'] != 1 else 'y'} "
             f"and {s['assessments']} live session{'s' * (s['assessments'] != 1)} {when}."]
    feelings = _all_feelings(d)
    if feelings:
        top = feelings.most_common(3)
        named = ", ".join(f"{e} ({n})" for e, n in top)
        lines.append(f"The feelings that came up most were: {named}.")
    p, u, o = _valence_split(d)
    if p + u:
        share = round(100 * u / (p + u))
        tone = ("mostly difficult" if share >= 65 else "mostly pleasant" if share <= 35 else "a mix of pleasant and difficult")
        lines.append(f"Overall your recorded feelings were {tone}: {p} pleasant and {u} difficult "
                     f"({share}% difficult).")
    if d["checkins"]["avg_intensity"] is not None:
        lines.append(f"On average your check-ins were {d['checkins']['avg_intensity']} out of 5 in intensity.")
    if d["strain_by_day"]:
        avg = round(sum(r["avg_strain"] * r["sessions"] for r in d["strain_by_day"]) /
                    sum(r["sessions"] for r in d["strain_by_day"]))
        level = "high" if avg >= 60 else "moderate" if avg >= 35 else "low"
        lines.append(f"Your emotional strain estimate from live sessions averaged {avg} out of 100 ({level}).")
    iv = d["interventions"]
    if iv["completed"]:
        lines.append(f"You completed {iv['completed']} wellness exercise{'s' * (iv['completed'] != 1)}. Well done.")
    if d.get("association"):
        a = d["association"]
        lines.append(f"On days with a completed exercise, your check-in intensity averaged {a['with_activity']} vs "
                     f"{a['without_activity']} on other days (an association in your data, not proof of cause).")
    return lines


# ---------------------------------------------------------------- charts
def _title(drawing: Drawing, text: str, y: float):
    drawing.add(String(0, y, text, fontName="Helvetica-Bold", fontSize=10, fillColor=INK))


def feelings_chart(feelings: Counter, width=170 * mm) -> Drawing | None:
    top = feelings.most_common(8)
    if not top:
        return None
    top = list(reversed(top))
    h = 22 + 16 * len(top)
    d = Drawing(width, h + 18)
    _title(d, "Feelings recorded (times)", h + 6)
    c = HorizontalBarChart()
    c.x, c.y, c.width, c.height = 80, 10, width - 110, h - 12
    c.data = [[n for _, n in top]]
    c.categoryAxis.categoryNames = [e for e, _ in top]
    c.categoryAxis.labels.fontSize = 8
    c.valueAxis.valueMin = 0
    c.valueAxis.labels.fontSize = 7
    c.valueAxis.valueStep = max(1, round(max(n for _, n in top) / 5))
    c.barWidth = 9
    c.bars.strokeColor = None
    for i, (e, _) in enumerate(top):
        c.bars[(0, i)].fillColor = _color(e, i)
    d.add(c)
    return d


def balance_pie(p: int, u: int, o: int, width=80 * mm) -> Drawing | None:
    if p + u + o == 0:
        return None
    d = Drawing(width + 30, 62 * mm)
    _title(d, "Pleasant vs difficult", 58 * mm)
    pie = Pie()
    pie.x, pie.y, pie.width, pie.height = 40, 16, 40 * mm, 40 * mm
    vals = [(p, "pleasant", "#22c55e"), (u, "difficult", "#ef4444"), (o, "other", "#94a3b8")]
    vals = [v for v in vals if v[0]]
    pie.data = [v[0] for v in vals]
    pie.labels = [f"{v[1]} {round(100 * v[0] / (p + u + o))}%" for v in vals]
    pie.simpleLabels = 1
    pie.slices.strokeColor = colors.white
    pie.slices.fontSize = 7
    for i, v in enumerate(vals):
        pie.slices[i].fillColor = colors.HexColor(v[2])
    d.add(pie)
    return d


def _line_chart(title: str, labels: list[str], series: list[tuple[str, list[float], object]], width=170 * mm,
                height=62 * mm, y_max: float | None = None) -> Drawing:
    d = Drawing(width, height + 14)
    _title(d, title, height + 4)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 30, 26, width - 150, height - 34
    lp.data = [[(i, v) for i, v in enumerate(vals)] for _, vals, _ in series]
    for i, (_, _, col) in enumerate(series):
        lp.lines[i].strokeColor = col
        lp.lines[i].strokeWidth = 1.6
        lp.lines[i].symbol = makeMarker("FilledCircle", size=3, fillColor=col, strokeColor=col)
    lp.xValueAxis.valueMin = -0.3
    lp.xValueAxis.valueMax = max(len(labels) - 0.7, 0.7)
    step = max(1, len(labels) // 8)
    lp.xValueAxis.valueSteps = list(range(0, len(labels), step))
    lp.xValueAxis.labelTextFormat = lambda v: labels[int(v)] if 0 <= int(v) < len(labels) else ""
    lp.xValueAxis.labels.fontSize = 7
    lp.xValueAxis.labels.angle = 30
    lp.xValueAxis.labels.dy = -6
    lp.yValueAxis.valueMin = 0
    top = y_max or max([max(v) for _, v, _ in series if v] + [1])
    lp.yValueAxis.valueMax = top
    lp.yValueAxis.valueStep = max(1, round(top / 4))
    lp.yValueAxis.labels.fontSize = 7
    d.add(lp)
    leg = Legend()
    leg.x, leg.y = width - 105, height - 12
    leg.fontSize = 8
    leg.alignment = "right"
    leg.colorNamePairs = [(col, name) for name, _, col in series]
    leg.deltay = 11
    d.add(leg)
    return d


def trend_chart(sec: dict) -> Drawing | None:
    lines = sec["data"]["emotion_lines"]
    keys, days = lines["keys"][: (3 if sec["key"] == "month" else 5)], lines["days"]
    if not keys or len(days) < 2:
        return None
    if sec["key"] == "year":  # one point per month
        months: dict[str, Counter] = defaultdict(Counter)
        for row in days:
            m = row["date"][:7]
            for k in keys:
                months[m][k] += int(row.get(k, 0))
        order = sorted(months)
        if len(order) < 2:
            return None
        labels = [datetime.strptime(m, "%Y-%m").strftime("%b %y") for m in order]
        series = [(k, [months[m][k] for m in order], _color(k, i)) for i, k in enumerate(keys)]
        return _line_chart("How often each feeling came up, per month", labels, series)
    labels = [date.fromisoformat(r["date"]).strftime("%d %b") for r in days]
    series = [(k, [int(r.get(k, 0)) for r in days], _color(k, i)) for i, k in enumerate(keys)]
    return _line_chart("How often each feeling came up, per day", labels, series)


def strain_chart(sec: dict) -> Drawing | None:
    rows = sec["data"]["strain_by_day"]
    if sec["key"] == "year":  # monthly average
        by_month: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            by_month[r["date"][:7]] += [r["avg_strain"]] * r["sessions"]
        order = sorted(by_month)
        labels = [datetime.strptime(m, "%Y-%m").strftime("%b %y") for m in order]
        values = [round(sum(by_month[m]) / len(by_month[m])) for m in order]
        title = "Emotional strain estimate, monthly average (live sessions, 0-100)"
    else:
        labels = [date.fromisoformat(r["date"]).strftime("%d %b") for r in rows]
        values = [r["avg_strain"] for r in rows]
        title = "Emotional strain estimate (live sessions, 0-100)"
    if len(values) < 2:
        return None
    return _line_chart(title, labels, [("strain", values, colors.HexColor("#ef4444"))], height=50 * mm, y_max=100)


# ---------------------------------------------------------------- document
def _table(rows: list[list], widths=None) -> Table:
    t = Table(rows, colWidths=widths, hAlign="LEFT", repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def build(user: User, sections: list[dict]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="EMORA wellness report", author="EMORA")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=TEAL, fontSize=22)
    h2 = ParagraphStyle("h2", parent=ss["Heading1"], textColor=TEAL, fontSize=16, spaceBefore=4)
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], textColor=INK, spaceBefore=8)
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=10.5, leading=14.5)
    bullet = ParagraphStyle("bullet", parent=body, leftIndent=10)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=MUTED)
    zone = safe_zone(user.timezone)
    generated = datetime.now(zone).strftime("%d %B %Y, %I:%M %p")

    story: list = [
        Paragraph("Your EMORA wellness report", h1),
        Paragraph(f"For <b>{user.display_name}</b> &middot; created {generated} ({user.timezone})", body),
        Spacer(1, 8),
        Paragraph("This report shows what you recorded in EMORA: check-ins, journal entries and live sessions. "
                  "Use the charts to notice your own patterns, for example which feelings come up most and how they "
                  "change over time.", body),
        Spacer(1, 6),
    ]
    overview = [["Period", "Check-ins", "Journal", "Live sessions", "Top feeling", "Avg strain"]]
    for sec in sections:
        d = sec["data"]
        top = _all_feelings(d).most_common(1)
        strain = d["strain_by_day"]
        avg = (round(sum(r["avg_strain"] * r["sessions"] for r in strain) / sum(r["sessions"] for r in strain))
               if strain else "-")
        overview.append([sec["title"], d["sufficiency"]["checkins"], d["journal"]["entries_saved"],
                         d["sufficiency"]["assessments"], top[0][0] if top else "-", avg])
    story += [Paragraph("At a glance", h3), _table(overview), Spacer(1, 8),
              Paragraph("Journal feelings come from an AI reading of your entries, replaced by your own correction where "
                        "you gave one. Live-session results describe visible and audible signals, and the strain value "
                        "is an estimate from those signals. None of this is a medical or psychological assessment.",
                        small)]

    for sec in sections:
        d = sec["data"]
        story += [PageBreak(), Paragraph(sec["title"], h2), Paragraph(sec["span"], small), Spacer(1, 6),
                  Paragraph("What stood out", h3)]
        story += [Paragraph(f"&bull; {line}", bullet) for line in summary_lines(sec)]
        feelings = _all_feelings(d)
        charts = [c for c in (feelings_chart(feelings),) if c]
        pie = balance_pie(*_valence_split(d))
        for c in charts:
            story += [Spacer(1, 8), c]
        if pie:
            story += [Spacer(1, 4), pie]
        for chart in (trend_chart(sec), strain_chart(sec)):
            if chart:
                story += [Spacer(1, 6), KeepTogether([chart])]
        events = d["events"][: (40 if sec["key"] == "day" else 15)]
        if events:
            label = "Everything you recorded today" if sec["key"] == "day" else "Most recent moments"
            rows = [["When", "Feeling", "From", "Detail"]] + [
                [e["local_time"], ", ".join(e["emotions"]), e["source"], e["detail"] or ""] for e in events]
            story += [Paragraph(label, h3), _table(rows, widths=[48 * mm, 50 * mm, 26 * mm, 50 * mm])]

    story += [Spacer(1, 14), Paragraph("If you ever feel unsafe, in India call 112 (emergency) or Tele-MANAS 14416 "
                                       "(free, 24x7, many languages).", small)]
    doc.build(story)
    return buf.getvalue()
