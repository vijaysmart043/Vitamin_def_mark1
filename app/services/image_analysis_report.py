"""PDF research reports for body-area image analysis."""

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
)


def _safe_text(value):
    return escape(str(value), quote=True).replace("\n", "<br/>")


def _append_matches(story, heading, matches, styles):
    story.append(Paragraph(heading, styles["Heading2"]))
    if not matches:
        story.append(Paragraph("No eligible matches were found.", styles["BodyText"]))
        return

    for match in matches:
        details = [
            "<b>Image identifier:</b> {}".format(
                _safe_text(match.get("image_id") or "Not recorded")
            ),
            "<b>Source:</b> {}".format(
                _safe_text(match.get("source_name") or "Not recorded")
            ),
            "<b>Source URL:</b> {}".format(
                _safe_text(match.get("source_url") or "Not recorded")
            ),
            "<b>Licence:</b> {}".format(
                _safe_text(match.get("licence") or "Not recorded")
            ),
            "<b>Review status:</b> {}".format(
                _safe_text(match.get("verification_status") or "Not recorded")
            ),
            "<b>Training approval:</b> {}".format(
                _safe_text(
                    match.get("training_approval_status", "Not recorded")
                )
            ),
            "<b>Match type:</b> {}".format(
                _safe_text(match.get("match_type", "Not recorded"))
            ),
        ]
        if match.get("perceptual_similarity") is not None:
            details.append(
                "<b>Perceptual similarity:</b> {:.1f}% "
                "(Hamming distance {})".format(
                    match["perceptual_similarity"] * 100,
                    match["hamming_distance"],
                )
            )
        story.append(Paragraph("<br/>".join(details), styles["BodyText"]))
        story.append(Spacer(1, 8))


def create_image_analysis_report(report):
    """Render a report dict produced by ``analyze_upload`` as a PDF."""
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.75 * inch,
        title="VitaScan AI Research Image Analysis Report",
        author="VitaScan AI",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "VitaScanImageAnalysisTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#172554"),
        alignment=TA_CENTER,
        spaceAfter=8,
    )
    small_style = ParagraphStyle(
        "VitaScanImageAnalysisSmall",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
    )

    story = [
        Paragraph("VitaScan AI", title_style),
        Paragraph("Research Image Analysis Report", styles["Heading2"]),
        Paragraph(
            "Generated: {}".format(
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            ),
            small_style,
        ),
        Spacer(1, 10),
        Paragraph("Upload identifier: {}".format(
            _safe_text(report.get("upload_id", "Not recorded"))
        ), styles["BodyText"]),
        Paragraph("Selected body area: {}".format(
            _safe_text(report.get("body_area_label", "Not selected"))
        ), styles["BodyText"]),
        Paragraph("Image validation status: {}".format(
            _safe_text(report.get("image_validation_status", "Unknown"))
        ), styles["BodyText"]),
        Paragraph("Image validation detail: {}".format(
            _safe_text(report.get("image_validation_message", ""))
        ), styles["BodyText"]),
    ]

    matches = report.get("dataset_matches") or {}
    _append_matches(
        story,
        "Exact image matches",
        matches.get("exact_matches", []),
        styles,
    )
    _append_matches(
        story,
        "Visually similar references",
        matches.get("similar_matches", []),
        styles,
    )
    story.append(Paragraph(
        "Similarity threshold: {}".format(
            _safe_text(matches.get("similarity_threshold", "Not available"))
        ),
        small_style,
    ))
    story.append(Paragraph(
        "Model availability: {}".format(
            _safe_text(report.get("model_availability_status", "Unknown"))
        ),
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "Model status detail: {}".format(
            _safe_text(report.get("model_availability_message", ""))
        ),
        styles["BodyText"],
    ))

    identity = report.get("model_identity")
    if identity:
        for label, key in (
            ("Model", "model_name"),
            ("Version", "model_version"),
            ("Architecture", "architecture"),
            ("Model SHA-256", "model_sha256"),
            ("Preprocessing version", "preprocessing_version"),
        ):
            story.append(Paragraph(
                "{}: {}".format(label, _safe_text(identity.get(key, ""))),
                styles["BodyText"],
            ))
    prediction = report.get("prediction")
    if prediction:
        story.append(Paragraph(
            "Experimental model output: {}".format(
                _safe_text(prediction.get("predicted_class", "Not recorded"))
            ),
            styles["BodyText"],
        ))
        story.append(Paragraph(
            "Raw model output score: {}".format(
                _safe_text(prediction.get("model_output_score", "Not recorded"))
            ),
            styles["BodyText"],
        ))
    else:
        story.append(Paragraph(
            "Experimental model output: Not generated; no compatible, "
            "validated pipeline is available.",
            styles["BodyText"],
        ))

    story.append(Paragraph(
        "Explainability status: {}".format(
            _safe_text(report.get("explainability_status", "Unknown"))
        ),
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "Grad-CAM: {}".format(
            "Available" if report.get("gradcam") else "Unavailable"
        ),
        styles["BodyText"],
    ))
    story.extend([
        Spacer(1, 12),
        Paragraph("Research limitation", styles["Heading2"]),
        Paragraph(
            _safe_text(report.get("disclaimer", "")),
            small_style,
        ),
        Paragraph(
            "Visual similarity is not evidence that images share a diagnosis. "
            "Dataset labels are not displayed as confirmed findings.",
            small_style,
        ),
    ])
    document.build(story)
    buffer.seek(0)
    return buffer
