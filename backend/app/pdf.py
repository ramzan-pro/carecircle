"""Server-side PDFs for the Visit Brief and weekly menu (PRD §3.4, §5.4)."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#17324d")
TEAL = colors.HexColor("#1f7a6d")
LINE = colors.HexColor("#d5dee6")

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_ss["Heading1"], textColor=NAVY, fontSize=15, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=_ss["Heading2"], textColor=TEAL, fontSize=10.5, spaceBefore=7, spaceAfter=3)
P = ParagraphStyle("p", parent=_ss["BodyText"], fontSize=8.6, leading=11)
SMALL = ParagraphStyle("s", parent=P, fontSize=7.3, textColor=colors.HexColor("#5b6876"))


def _p(t, st=P):
    return Paragraph(escape(str(t)) if t is not None else "—", st)


def _table(rows, widths, header=True):
    t = Table([[_p(c) if not isinstance(c, Paragraph) else c for c in r] for r in rows], colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef4"))]
    t.setStyle(TableStyle(style))
    return t


def _footer(text):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6b7785"))
        canvas.drawString(14 * mm, 9 * mm, text)
        canvas.drawRightString(A4[0] - 14 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def brief_pdf(c: dict, points: list[dict], member_name: str, created: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=15 * mm,
                            title=f"Discussion Points for Doctor – {member_name}")
    W = A4[0] - 28 * mm
    m, v = c["member"], c["visit"]
    el = [Paragraph("Discussion Points for Doctor", H1),
          _p(f"{m['name']} · {v.get('specialty') or 'Doctor visit'}"
             + (f" · {v['doctor']}" if v.get("doctor") else "") + (f" · {v['date'][:10]}" if v.get("date") else "")
             + (" · SYNTHETIC DEMO DATA" if m.get("is_synthetic") else ""), SMALL)]
    if c.get("overview"):
        el += [Spacer(1, 4), _p(c["overview"])]
    el.append(Paragraph("Points to discuss", H2))
    el.append(_table([["#", "Point", "Discussed?"]] + [[str(i + 1), p["text"], ""] for i, p in enumerate(points)],
                     [8 * mm, W - 30 * mm, 22 * mm]))
    el.append(Paragraph("Basic health details", H2))
    el.append(_table([
        ["Age / gender", f"{m.get('age')} / {m.get('gender') or '—'}", "Blood group", m.get("blood_group") or "—"],
        ["Height / weight", f"{m.get('height_cm') or '—'} cm / {m.get('weight_kg') or '—'} kg", "Measured", m.get("measured_on") or "—"],
        ["Allergies", ", ".join(f"{a['allergen']} ({a['severity']})" for a in m.get("allergies", [])) or "None recorded",
         "Conditions", ", ".join(x["name"] for x in m.get("conditions", [])) or "None recorded"],
    ], [28 * mm, W / 2 - 28 * mm, 24 * mm, W / 2 - 24 * mm], header=False))
    if c.get("reason", {}).get("text"):
        el += [Paragraph("Reason for visit", H2), _p(c["reason"]["text"] + (f" (since {c['reason']['since']})" if c["reason"].get("since") else ""))]
    el.append(Paragraph("Medicines currently taken", H2))
    meds = c.get("medications", [])
    el.append(_table([["Medicine", "Instructions (as written)", "Since", "Prescribed by"]]
                     + [[f"{x['name']} {x.get('strength') or ''}" + (f" ({x['generic']})" if x.get("generic") else ""),
                         x.get("instructions") or "—", x.get("start_date") or "—", x.get("prescribed_by") or "—"] for x in meds]
                     if meds else [["None recorded"]], [W * .3, W * .36, W * .14, W * .2] if meds else [W], header=bool(meds)))
    res = c.get("results", [])
    el.append(Paragraph("Recent test results", H2))
    el.append(_table([["Test", "Result", "Printed range", "Marked", "Date", "Previous"]]
                     + [[r["test_name"], f"{r['value']} {r.get('unit') or ''}", r.get("ref") or "—", r["flag"].replace("_", " "),
                         r.get("date") or "—", (r["previous"]["value"] if r.get("previous") else "—")] for r in res]
                     if res else [["No results recorded"]], [W * .24, W * .15, W * .2, W * .12, W * .13, W * .16] if res else [W],
                     header=bool(res)))
    pv = c.get("previous_visits", [])
    if pv:
        el.append(Paragraph("Previous visits", H2))
        el.append(_table([["Date", "Doctor", "Documented diagnosis", "Instructions"]]
                         + [[x["date"], f"{x.get('doctor') or '—'} ({x.get('specialty') or '—'})", x.get("diagnosis") or "—",
                             x.get("instructions") or "—"] for x in pv], [W * .14, W * .26, W * .28, W * .32]))
    fh = c.get("family_history", [])
    el.append(Paragraph("Health problems in the family", H2))
    el.append(_table([["Relative", "Condition", "Degree", "Onset age"]]
                     + [[f"{x['relationship']} ({x['person_name']})", x["condition"], x["degree_label"], x.get("onset_age") or "—"] for x in fh]
                     if fh else [["None recorded"]], [W * .38, W * .32, W * .16, W * .14] if fh else [W], header=bool(fh)))
    ch = c.get("changes_since_last_visit", {})
    if ch.get("since"):
        el.append(Paragraph("What's new since last visit", H2))
        el.append(_p(f"Since {ch['since']}: {ch['new_results']} new result(s); new medicines: {', '.join(ch['new_medicines']) or 'none'}; "
                     f"stopped: {', '.join(ch['stopped_medicines']) or 'none'}; {ch['new_documents']} new document(s)."))
    el += [Spacer(1, 6), _p(c.get("disclaimer", ""), SMALL)]
    doc.build(el, onFirstPage=_footer(f"CareCircle · Discussion Points for Doctor · {created}"),
              onLaterPages=_footer(f"CareCircle · Discussion Points for Doctor · {created}"))
    return buf.getvalue()


def menu_pdf(plan: dict, items: list[dict], family_name: str, week_start: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=15 * mm,
                            title=f"Weekly menu – {family_name}")
    W = A4[0] - 24 * mm
    days = plan.get("days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    grid = {(i["day_index"], i["meal"]): i["dish"] for i in items}
    rows = [["Day", "Breakfast", "Lunch", "Dinner", "Snack"]]
    for d, name in enumerate(days):
        rows.append([name] + [grid.get((d, m), "—") for m in ("breakfast", "lunch", "dinner", "snack")])
    el = [Paragraph(f"Family menu – week of {week_start}", H1),
          _p("One menu the whole family can eat, with notes for each member. General healthy-eating guidance, not a medical diet.", SMALL),
          Spacer(1, 4), _table(rows, [W * .12, W * .22, W * .22, W * .24, W * .2])]
    if plan.get("adjustments"):
        el.append(Paragraph("Notes for each member", H2))
        for a in plan["adjustments"]:
            el.append(Paragraph(f"<b>{escape(a['member'])}</b>: " + escape(" ".join(a["notes"])), P))
    if plan.get("grocery_list"):
        el.append(Paragraph("Grocery list", H2))
        gl = plan["grocery_list"]
        half = (len(gl) + 1) // 2

        def fmt(x):
            return f"{x['item']} ({x['group']})"
        rows = [[fmt(gl[i]), fmt(gl[i + half]) if i + half < len(gl) else ""] for i in range(half)]
        el.append(_table(rows, [W / 2, W / 2], header=False))
    doc.build(el, onFirstPage=_footer("CareCircle · Weekly menu"), onLaterPages=_footer("CareCircle · Weekly menu"))
    return buf.getvalue()
