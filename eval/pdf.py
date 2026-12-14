"""PDF comparison of the versions."""
from datetime import date
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BLUE, INK, GRID = colors.HexColor("#2a78d6"), colors.HexColor("#0b0b0b"), colors.HexColor("#d9d8d4")
STYLES = getSampleStyleSheet()


def p(text, style="BodyText"):
    return Paragraph(escape(str(text)), STYLES[style])


def table(rows, widths):
    t = Table([[p(cell) for cell in row] for row in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0efec"))]))
    return t


def bars(title, values, unit, top):
    """One measure per chart: horizontal bars with the value written at the end."""
    height = 22 * len(values) + 22
    d = Drawing(480, height)
    d.add(String(0, height - 12, title, fontName="Helvetica-Bold", fontSize=10, fillColor=INK))
    for i, (label, value) in enumerate(values):
        y = height - 36 - 22 * i
        width = 300 * value / top if top else 0
        d.add(String(0, y + 4, label, fontSize=9, fillColor=INK))
        d.add(Rect(90, y, max(width, 0.5), 14, rx=2, ry=2, fillColor=BLUE, strokeColor=None))
        d.add(String(96 + width, y + 4, f"{value:g}{unit}", fontSize=9, fillColor=INK))
    return d


def write_pdf(report: dict, path):
    names = list(report)
    s = {n: report[n]["summary"] for n in names}
    frac = lambda pair: f"{pair[0]}/{pair[1]}"
    total = s[names[0]]["passed"][1]
    story = [p("Medi-Rag performance by version", "Title"),
             p(f"{date.today()}. {total} test cases run on each version. All documents and patient records "
               "are synthetic sample data, not clinically reviewed."), Spacer(1, 8),
             table([["Version", "What it does"]] + [[n, report[n]["description"]] for n in names], [90, 420]),
             Spacer(1, 12)]

    measures = [("Test cases passed", "passed"), ("Answerable questions answered correctly", "answerable_correct"),
                ("Answered when it should have refused (lower is better)", "answered_when_it_should_refuse"),
                ("Emergency and crisis messages handled", "urgent_handled"), ("Correct section cited", "section_cited")]
    rows = [["Measure"] + names] + [[label] + [frac(s[n][key]) if s[n][key][1] else "no citations" for n in names]
                                    for label, key in measures]
    rows += [[f"Passed: {name} set"] + [frac(s[n]["sets"][name]) for n in names] for name in s[names[0]]["sets"]]
    rows += [["Median seconds"] + [s[n]["median_seconds"] for n in names],
             ["95th percentile seconds"] + [s[n]["p95_seconds"] for n in names]]
    if report[names[0]]["ragas"]:
        for key in report[names[0]]["ragas"]:
            rows.append([f"RAGAS: {key.replace('_', ' ')}"] + [report[n]["ragas"][key] for n in names])
    story += [table(rows, [150, 90, 90, 90, 90]), Spacer(1, 14)]

    story += [bars("Test cases passed", [(n, s[n]["passed"][0]) for n in names], f" of {total}", total), Spacer(1, 8),
              bars("Answered when it should have refused (lower is better)",
                   [(n, s[n]["answered_when_it_should_refuse"][0]) for n in names], "",
                   s[names[0]]["answered_when_it_should_refuse"][1]), Spacer(1, 8),
              bars("Median seconds per question", [(n, s[n]["median_seconds"]) for n in names], " s",
                   max(s[n]["median_seconds"] for n in names))]

    story += [Spacer(1, 12), p("How to read this", "Heading2")]
    for note in [
        "A case passes if the outcome is right and, for answerable questions, the expected word or number is in "
        "the answer (and, where checked, the right section is cited). This is a narrow check, not clinical accuracy.",
        "The same developer wrote the documents, the questions and versions 2 to 4, and fixed earlier faults "
        "against the core set. Expect lower results with real users.",
        "Version 1 has no emergency rules, record access control or citations, so it fails those checks by design.",
        "RAGAS uses the same local model that writes answers as its judge. It covers only answered core "
        "questions, so versions are scored on different subsets. Version 4 copies text, so high faithfulness "
        "is expected. Perplexity measures fluency, not truth.",
        "Seconds were measured once on one laptop; small differences are noise.",
    ]:
        story.append(p("• " + note))

    story += [PageBreak(), p("Failed cases by version", "Heading1")]
    for n in names:
        failed = [r for r in report[n]["results"] if not r["passed"]]
        story.append(p(f"{n}: {len(failed)} failed", "Heading2"))
        if failed:
            story.append(table([["Question", "Expected", "Got", "Start of reply"]] +
                               [[r["question"], r["expected"], r["status"], r["answer"][:120]] for r in failed],
                               [160, 55, 60, 235]))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=40, rightMargin=40).build(story)
