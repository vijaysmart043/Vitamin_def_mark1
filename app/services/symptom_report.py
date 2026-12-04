"""PDF rendering for validated symptom exploration results."""

from datetime import datetime, timezone
from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _safe_paragraph_text(value):
    return escape(str(value), quote=True).replace("\n", "<br/>")


def _report_footer(canvas, document):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.drawString(0.65 * inch, 0.4 * inch, "VitaScan AI - Educational report, not a medical diagnosis")
    canvas.drawRightString(7.85 * inch, 0.4 * inch, "Page {}".format(document.page))
    canvas.restoreState()


def create_symptom_report(results):
    """Create an in-memory PDF from results returned by match_symptoms()."""
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.75 * inch,
        title="VitaScan AI Symptom Exploration Report",
        author="VitaScan AI",
    )
    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "VitaScanTitle",
        parent=base_styles["Title"],
        textColor=colors.HexColor("#172554"),
        alignment=TA_CENTER,
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "VitaScanSection",
        parent=base_styles["Heading2"],
        textColor=colors.HexColor("#172554"),
        spaceBefore=14,
        spaceAfter=7,
    )
    nutrient_style = ParagraphStyle(
        "VitaScanNutrient",
        parent=base_styles["Heading3"],
        textColor=colors.HexColor("#2563eb"),
        spaceBefore=9,
        spaceAfter=5,
    )
    body_style = base_styles["BodyText"]
    small_style = ParagraphStyle(
        "VitaScanSmall",
        parent=body_style,
        fontSize=8.5,
        leading=12,
    )

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story = [
        Paragraph("VitaScan AI", title_style),
        Paragraph("Symptom Exploration - Educational Report", base_styles["Heading2"]),
        Paragraph("Generated: {}".format(generated_at), small_style),
        Spacer(1, 10),
        Paragraph("Selected symptoms", section_style),
    ]

    symptom_rows = [
        [
            Paragraph("<b>Symptom</b>", small_style),
            Paragraph("<b>Category</b>", small_style),
        ]
    ]
    for selected in results["selected"]:
        symptom_rows.append([
            Paragraph(_safe_paragraph_text(selected["label"]), small_style),
            Paragraph(_safe_paragraph_text(selected["group"]), small_style),
        ])
    symptom_table = Table(symptom_rows, colWidths=[3.35 * inch, 3.35 * inch], repeatRows=1)
    symptom_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf0fb")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#172554")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(symptom_table)

    metrics = results["metrics"]
    story.extend([
        Paragraph("Educational rule-match metrics", section_style),
        Paragraph(
            "Selected symptoms: {} | Nutrient associations: {} | "
            "Unique symptoms matched: {} | Symptom coverage: {}%".format(
                metrics["selected_count"],
                metrics["association_count"],
                metrics["matched_count"],
                metrics["coverage_percentage"],
            ),
            body_style,
        ),
        Paragraph(
            "Symptom coverage = unique selected symptoms matched to one or more "
            "nutrient rules divided by total unique selected symptoms, multiplied "
            "by 100. Nutrient coverage = unique selected symptoms matched to that "
            "nutrient divided by total unique selected symptoms, multiplied by 100. "
            "These are educational rule-match statistics only, not probabilities, "
            "clinical risk, or diagnostic confidence.",
            small_style,
        ),
        Paragraph("Potential nutritional associations", section_style),
    ])

    story.append(Paragraph("Selected symptom category distribution", section_style))
    for category in metrics["category_distribution"]:
        story.append(
            Paragraph(
                "{}: {} selected symptom(s), {}% of the selection.".format(
                    _safe_paragraph_text(category["name"]),
                    category["count"],
                    category["percentage"],
                ),
                body_style,
            )
        )

    if results["associations"]:
        for association in results["associations"]:
            story.extend([
                Paragraph(_safe_paragraph_text(association["nutrient"]), nutrient_style),
                Paragraph(
                    "Educational rule-match count: {}. Nutrient association coverage: {}%.".format(
                        association["match_count"],
                        association["coverage_percentage"],
                    ),
                    body_style,
                ),
                Paragraph(
                    "<b>Matched symptoms:</b> {}".format(
                        _safe_paragraph_text(", ".join(association["matched_symptoms"]))
                    ),
                    body_style,
                ),
                Paragraph(
                    "<b>Educational explanation:</b> {}".format(
                        _safe_paragraph_text(association["explanation"])
                    ),
                    body_style,
                ),
                Paragraph(
                    "<b>Other possible explanations:</b> {}".format(
                        _safe_paragraph_text(association["alternatives"])
                    ),
                    body_style,
                ),
                Paragraph(
                    "<b>Related educational topic:</b> {}".format(
                        _safe_paragraph_text(association["topic"])
                    ),
                    body_style,
                ),
            ])
            for label, url in association["links"]:
                safe_label = _safe_paragraph_text(label)
                safe_url = escape(url, quote=True)
                story.append(
                    Paragraph(
                        '<link href="{}" color="#2563eb">{}</link>'.format(
                            safe_url,
                            safe_label,
                        ),
                        small_style,
                    )
                )
    else:
        story.append(Paragraph("No approved nutrient rules matched these symptoms.", body_style))

    if metrics["unmatched_symptoms"]:
        story.extend([
            Paragraph("Selected symptoms without a rule match", section_style),
            Paragraph(_safe_paragraph_text(", ".join(metrics["unmatched_symptoms"])), body_style),
        ])

    story.extend([
        Spacer(1, 14),
        Paragraph("Educational disclaimer", section_style),
        Paragraph(
            "This report summarizes educational associations from a rule-based "
            "symptom exploration tool. It is not a medical diagnosis, does not "
            "confirm or rule out a nutrient deficiency, and does not replace "
            "assessment by a qualified healthcare professional. Symptoms can "
            "have many causes. Do not start supplements based only on this report.",
            body_style,
        ),
    ])
    document.build(story, onFirstPage=_report_footer, onLaterPages=_report_footer)
    buffer.seek(0)
    return buffer
