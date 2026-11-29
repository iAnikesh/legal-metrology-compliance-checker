"""ReportLab PDF compliance report generator."""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from PIL import Image as PILImage, UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .templates.report_schema import (
    OFFICIAL_DISCLAIMER,
    EvidenceImageItem,
    ReportData,
)
from .templates.styles import (
    BORDER_COLOR_HEX,
    BRAND_PRIMARY_HEX,
    BRAND_SECONDARY_HEX,
    SURFACE_ALT_HEX,
    TEXT_MUTED_HEX,
    TEXT_PRIMARY_HEX,
    get_status_hex,
    sanitize_for_pdf,
)

logger = logging.getLogger(__name__)

CONTENT_WIDTH = 7.0 * inch  # A4 width (8.27 in) minus 0.635 in margins on each side


def _p_text(value: object) -> str:
    """Escape and normalize text safely for ReportLab Paragraph XML."""
    cleaned = sanitize_for_pdf(value)
    if not cleaned:
        return "-"
    return escape(cleaned)


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "app_title": ParagraphStyle(
            "AppTitle",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=colors.HexColor("#FFFFFF"),
            wordWrap="CJK",
        ),
        "app_subtitle": ParagraphStyle(
            "AppSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#CBD5E1"),
            wordWrap="CJK",
        ),
        "section_heading": ParagraphStyle(
            "SectionHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            spaceBefore=12,
            spaceAfter=6,
            textColor=colors.HexColor(BRAND_PRIMARY_HEX),
            wordWrap="CJK",
        ),
        "cell": ParagraphStyle(
            "TableCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor(TEXT_PRIMARY_HEX),
            wordWrap="CJK",
        ),
        "cell_bold": ParagraphStyle(
            "TableCellBold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor(TEXT_PRIMARY_HEX),
            wordWrap="CJK",
        ),
        "cell_muted": ParagraphStyle(
            "TableCellMuted",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=colors.HexColor(TEXT_MUTED_HEX),
            wordWrap="CJK",
        ),
        "th": ParagraphStyle(
            "TableHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#FFFFFF"),
            wordWrap="CJK",
        ),
        "metric_label": ParagraphStyle(
            "MetricLabel",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            alignment=TA_CENTER,
            textColor=colors.HexColor(TEXT_MUTED_HEX),
            wordWrap="CJK",
        ),
        "metric_value": ParagraphStyle(
            "MetricValue",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            alignment=TA_CENTER,
            textColor=colors.HexColor(TEXT_PRIMARY_HEX),
        ),
        "caption": ParagraphStyle(
            "ImageCaption",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            alignment=TA_CENTER,
            textColor=colors.HexColor(BRAND_SECONDARY_HEX),
            wordWrap="CJK",
        ),
        "disclaimer": ParagraphStyle(
            "Disclaimer",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor("#334155"),
            wordWrap="CJK",
        ),
        "empty_note": ParagraphStyle(
            "EmptyNote",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor(TEXT_MUTED_HEX),
            wordWrap="CJK",
        ),
    }


def _status_paragraph(status: str, styles: dict[str, ParagraphStyle]) -> Paragraph:
    norm = (status or "PENDING").strip().upper()
    color_hex = get_status_hex(norm, "hex")
    style = ParagraphStyle(
        f"Status_{norm}",
        parent=styles["cell_bold"],
        textColor=colors.HexColor(color_hex),
        alignment=TA_LEFT,
    )
    return Paragraph(_p_text(norm), style)


def _make_rl_image(
    image_bytes: Optional[bytes],
    max_width: float,
    max_height: float,
) -> Optional[RLImage]:
    if not image_bytes:
        return None
    try:
        with PILImage.open(io.BytesIO(image_bytes)) as img:
            w, h = img.size
        if w <= 0 or h <= 0:
            return None
        scale = min(max_width / float(w), max_height / float(h))
        draw_w = max(24.0, w * scale)
        draw_h = max(24.0, h * scale)
        return RLImage(io.BytesIO(image_bytes), width=draw_w, height=draw_h)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Skipping corrupt image in PDF generation: %s", exc)
        return None


def _base_table_style() -> list:
    return [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BRAND_PRIMARY_HEX)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(BORDER_COLOR_HEX)),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(SURFACE_ALT_HEX)]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]


def _draw_page_footer(canvas, doc, report_data: ReportData) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor(TEXT_MUTED_HEX))
    footer_left = sanitize_for_pdf(
        f"{report_data.header.application_name} | Report ID: {report_data.header.report_id} | Scan ID: {report_data.header.scan_id}"
    )
    canvas.drawString(doc.leftMargin, 0.4 * inch, footer_left[:105])
    canvas.drawRightString(
        A4[0] - doc.rightMargin,
        0.4 * inch,
        f"Page {doc.page}",
    )
    canvas.restoreState()


def generate_pdf_report(
    report_data: ReportData,
    output_path: str | Path | None = None,
) -> bytes:
    """Render a complete compliance inspection PDF report and return its bytes."""
    buffer = io.BytesIO()
    styles = _build_styles()
    margin = (A4[0] - CONTENT_WIDTH) / 2.0

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=0.6 * inch,
        bottomMargin=0.65 * inch,
        title=f"Compliance Report - {sanitize_for_pdf(report_data.product.product_name)}",
        author=sanitize_for_pdf(report_data.header.application_name),
    )

    story: list = []

    # 1. Header Banner + Metadata
    banner = Table(
        [
            [
                Paragraph(_p_text(report_data.header.application_name), styles["app_title"]),
                Paragraph(
                    f"<b>LEGAL METROLOGY INSPECTION REPORT</b><br/>"
                    f"<font size='8' color='#CBD5E1'>Generated: {_p_text(report_data.header.inspection_date)}</font>",
                    ParagraphStyle(
                        "BannerRight",
                        parent=styles["app_subtitle"],
                        alignment=TA_RIGHT,
                    ),
                ),
            ]
        ],
        colWidths=[CONTENT_WIDTH * 0.56, CONTENT_WIDTH * 0.44],
    )
    banner.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(BRAND_PRIMARY_HEX)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ])
    )
    story.append(banner)
    story.append(Spacer(1, 8))

    header_meta = Table(
        [
            [
                Paragraph("<b>Report ID</b>", styles["cell_muted"]),
                Paragraph(_p_text(report_data.header.report_id), styles["cell"]),
                Paragraph("<b>Inspection Date</b>", styles["cell_muted"]),
                Paragraph(_p_text(report_data.header.inspection_date), styles["cell"]),
            ],
            [
                Paragraph("<b>Scan ID</b>", styles["cell_muted"]),
                Paragraph(_p_text(report_data.header.scan_id), styles["cell"]),
                Paragraph("<b>Application</b>", styles["cell_muted"]),
                Paragraph(_p_text(report_data.header.application_name), styles["cell"]),
            ],
        ],
        colWidths=[1.1 * inch, 2.4 * inch, 1.15 * inch, 2.35 * inch],
    )
    header_meta.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SURFACE_ALT_HEX)),
            ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(BORDER_COLOR_HEX)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(header_meta)

    # 2. Product Details
    story.append(Paragraph("1. Product Details", styles["section_heading"]))
    product_rows = [
        [
            Paragraph("<b>Product Name</b>", styles["cell_muted"]),
            Paragraph(_p_text(report_data.product.product_name), styles["cell_bold"]),
            Paragraph("<b>Brand</b>", styles["cell_muted"]),
            Paragraph(_p_text(report_data.product.brand or "Not available"), styles["cell"]),
        ],
        [
            Paragraph("<b>Category</b>", styles["cell_muted"]),
            Paragraph(_p_text(report_data.product.category or "Not specified"), styles["cell"]),
            Paragraph("<b>Barcode</b>", styles["cell_muted"]),
            Paragraph(_p_text(report_data.product.barcode or "Not available"), styles["cell"]),
        ],
    ]
    prod_table = Table(product_rows, colWidths=[1.15 * inch, 2.55 * inch, 0.95 * inch, 2.35 * inch])
    prod_table.setStyle(
        TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(BORDER_COLOR_HEX)),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(SURFACE_ALT_HEX)),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(SURFACE_ALT_HEX)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(prod_table)

    # 3. Compliance Summary
    story.append(Paragraph("2. Compliance Summary", styles["section_heading"]))
    cs = report_data.compliance_summary
    overall_color = get_status_hex(cs.overall_status, "hex")
    overall_bg = get_status_hex(cs.overall_status, "bg_hex")

    summary_cards = Table(
        [
            [
                Paragraph("OVERALL VERDICT", styles["metric_label"]),
                Paragraph("PASS", styles["metric_label"]),
                Paragraph("FAIL", styles["metric_label"]),
                Paragraph("NEEDS_REVIEW", styles["metric_label"]),
            ],
            [
                Paragraph(
                    f"<b>{_p_text(cs.overall_status)}</b>",
                    ParagraphStyle(
                        "OverallVal",
                        parent=styles["metric_value"],
                        fontSize=12,
                        textColor=colors.HexColor(overall_color),
                    ),
                ),
                Paragraph(
                    str(cs.pass_count),
                    ParagraphStyle(
                        "PassVal",
                        parent=styles["metric_value"],
                        textColor=colors.HexColor(get_status_hex("PASS", "hex")),
                    ),
                ),
                Paragraph(
                    str(cs.fail_count),
                    ParagraphStyle(
                        "FailVal",
                        parent=styles["metric_value"],
                        textColor=colors.HexColor(get_status_hex("FAIL", "hex")),
                    ),
                ),
                Paragraph(
                    str(cs.needs_review_count),
                    ParagraphStyle(
                        "ReviewVal",
                        parent=styles["metric_value"],
                        textColor=colors.HexColor(get_status_hex("NEEDS_REVIEW", "hex")),
                    ),
                ),
            ],
        ],
        colWidths=[CONTENT_WIDTH * 0.31, CONTENT_WIDTH * 0.23, CONTENT_WIDTH * 0.23, CONTENT_WIDTH * 0.23],
    )
    summary_cards.setStyle(
        TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(BORDER_COLOR_HEX)),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(overall_bg)),
            ("BACKGROUND", (1, 0), (1, -1), colors.HexColor(get_status_hex("PASS", "bg_hex"))),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(get_status_hex("FAIL", "bg_hex"))),
            ("BACKGROUND", (3, 0), (3, -1), colors.HexColor(get_status_hex("NEEDS_REVIEW", "bg_hex"))),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(summary_cards)

    # 4. Extracted Declarations
    story.append(Paragraph("3. Extracted Declarations", styles["section_heading"]))
    if not report_data.declarations:
        story.append(
            Paragraph("No extracted product declarations were recorded for this scan.", styles["empty_note"])
        )
    else:
        decl_rows = [
            [
                Paragraph("Declaration Field", styles["th"]),
                Paragraph("Extracted Value", styles["th"]),
                Paragraph("Source Text", styles["th"]),
                Paragraph("Confidence", styles["th"]),
                Paragraph("Status", styles["th"]),
            ]
        ]
        for decl in report_data.declarations:
            val_display = decl.effective_value or "Not detected"
            if decl.corrected_value and decl.value and decl.corrected_value != decl.value:
                val_display = f"{decl.corrected_value} (Manual; AI: {decl.value})"
            conf_display = (
                f"{round(decl.confidence * 100)}%"
                if decl.confidence is not None
                else "-"
            )
            decl_rows.append([
                Paragraph(_p_text(decl.label), styles["cell_bold"]),
                Paragraph(_p_text(val_display), styles["cell"]),
                Paragraph(_p_text(decl.source_text or "-"), styles["cell_muted"]),
                Paragraph(_p_text(conf_display), styles["cell"]),
                _status_paragraph(decl.status, styles),
            ])
        decl_table = Table(
            decl_rows,
            colWidths=[1.45 * inch, 1.85 * inch, 1.85 * inch, 0.75 * inch, 1.1 * inch],
            repeatRows=1,
        )
        decl_table.setStyle(TableStyle(_base_table_style()))
        story.append(decl_table)

    # 5. Rule Details
    story.append(Paragraph("4. Rule Details", styles["section_heading"]))
    if not report_data.rule_results:
        story.append(
            Paragraph("No regulatory rule evaluations were recorded for this scan.", styles["empty_note"])
        )
    else:
        rule_rows = [
            [
                Paragraph("Rule #", styles["th"]),
                Paragraph("Description", styles["th"]),
                Paragraph("Ver / Eff. Date", styles["th"]),
                Paragraph("Source", styles["th"]),
                Paragraph("Result", styles["th"]),
                Paragraph("Explanation", styles["th"]),
            ]
        ]
        for rule in report_data.rule_results:
            ver_eff = f"v{rule.version}\n{rule.effective_date}"
            rule_label = f"{rule.rule_number}" if rule.rule_id == "N/A" else f"{rule.rule_number} ({rule.rule_id})"
            expl = rule.explanation or "-"
            if rule.field:
                expl = f"[{rule.field}] {expl}"
            rule_rows.append([
                Paragraph(_p_text(rule_label), styles["cell_bold"]),
                Paragraph(_p_text(rule.description or "-"), styles["cell"]),
                Paragraph(_p_text(ver_eff).replace("\n", "<br/>"), styles["cell_muted"]),
                Paragraph(_p_text(rule.source or "-"), styles["cell_muted"]),
                _status_paragraph(rule.result, styles),
                Paragraph(_p_text(expl), styles["cell"]),
            ])
        rule_table = Table(
            rule_rows,
            colWidths=[0.95 * inch, 1.45 * inch, 0.9 * inch, 1.15 * inch, 0.9 * inch, 1.65 * inch],
            repeatRows=1,
        )
        rule_table.setStyle(TableStyle(_base_table_style()))
        story.append(rule_table)

    # 6. Evidence (Original + Annotated Images + Bounding-Box Table)
    story.append(Paragraph("5. Evidence", styles["section_heading"]))
    if not report_data.evidence_images:
        story.append(
            Paragraph("No product images were available for visual evidence embedding.", styles["empty_note"])
        )
    else:
        for idx, ev_img in enumerate(report_data.evidence_images):
            orig_rl = _make_rl_image(ev_img.original_bytes, max_width=3.2 * inch, max_height=3.6 * inch)
            ann_rl = _make_rl_image(ev_img.annotated_bytes, max_width=3.2 * inch, max_height=3.6 * inch)
            if orig_rl is None and ann_rl is None:
                continue

            left_cell = (
                [orig_rl, Spacer(1, 4), Paragraph(_p_text(f"Original Image ({ev_img.label})"), styles["caption"])]
                if orig_rl is not None
                else [Paragraph("Original image unavailable", styles["empty_note"])]
            )
            right_cell = (
                [ann_rl, Spacer(1, 4), Paragraph(_p_text(f"Annotated Image ({ev_img.label})"), styles["caption"])]
                if ann_rl is not None
                else [Paragraph("Annotated image unavailable", styles["empty_note"])]
            )
            img_pair = Table(
                [[left_cell, right_cell]],
                colWidths=[CONTENT_WIDTH * 0.5, CONTENT_WIDTH * 0.5],
            )
            img_pair.setStyle(
                TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(BORDER_COLOR_HEX)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SURFACE_ALT_HEX)),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ])
            )
            story.append(KeepTogether([img_pair, Spacer(1, 8)]))

    if not report_data.bounding_box_evidence:
        story.append(
            Paragraph("No bounding-box coordinates were recorded for this inspection.", styles["empty_note"])
        )
    else:
        box_rows = [
            [
                Paragraph("Field / Rule", styles["th"]),
                Paragraph("Image ID", styles["th"]),
                Paragraph("Bounding Box [x1, y1, x2, y2]", styles["th"]),
                Paragraph("Source Text", styles["th"]),
                Paragraph("Status", styles["th"]),
            ]
        ]
        for box in report_data.bounding_box_evidence:
            coords_str = "[" + ", ".join(str(round(v, 1)) for v in box.bounding_box) + "]"
            box_rows.append([
                Paragraph(_p_text(box.label), styles["cell_bold"]),
                Paragraph(_p_text(box.image_id or "-"), styles["cell_muted"]),
                Paragraph(_p_text(coords_str), styles["cell"]),
                Paragraph(_p_text(box.source_text or "-"), styles["cell_muted"]),
                _status_paragraph(box.status, styles),
            ])
        box_table = Table(
            box_rows,
            colWidths=[1.4 * inch, 1.3 * inch, 1.45 * inch, 1.85 * inch, 1.0 * inch],
            repeatRows=1,
        )
        box_table.setStyle(TableStyle(_base_table_style()))
        story.append(box_table)

    # 7. Ingredient Screening
    story.append(Paragraph("6. Ingredient Screening", styles["section_heading"]))
    if not report_data.ingredient_screening:
        if report_data.raw_ingredients:
            raw_list = ", ".join(report_data.raw_ingredients)
            story.append(
                Paragraph(
                    _p_text(
                        f"Extracted ingredients ({raw_list}) did not match restricted or monitored additives in the configured database."
                    ),
                    styles["empty_note"],
                )
            )
        else:
            story.append(
                Paragraph("No screened additive records were detected for this scan.", styles["empty_note"])
            )
    else:
        ing_rows = [
            [
                Paragraph("Ingredient", styles["th"]),
                Paragraph("INS #", styles["th"]),
                Paragraph("Group", styles["th"]),
                Paragraph("India Status", styles["th"]),
                Paragraph("EU Status", styles["th"]),
                Paragraph("US Status", styles["th"]),
                Paragraph("Source", styles["th"]),
                Paragraph("Verified", styles["th"]),
            ]
        ]
        for ing in report_data.ingredient_screening:
            ing_rows.append([
                Paragraph(_p_text(ing.name), styles["cell_bold"]),
                Paragraph(_p_text(ing.ins_number or "-"), styles["cell"]),
                Paragraph(_p_text(ing.group), styles["cell_bold"]),
                _status_paragraph(ing.india_status, styles),
                _status_paragraph(ing.eu_status, styles),
                _status_paragraph(ing.us_status, styles),
                Paragraph(_p_text(ing.source), styles["cell_muted"]),
                Paragraph(_p_text(ing.verification_date), styles["cell_muted"]),
            ])
        ing_table = Table(
            ing_rows,
            colWidths=[
                1.0 * inch,
                0.65 * inch,
                0.5 * inch,
                0.9 * inch,
                0.9 * inch,
                1.0 * inch,
                1.25 * inch,
                0.8 * inch,
            ],
            repeatRows=1,
        )
        ing_table.setStyle(TableStyle(_base_table_style()))
        story.append(ing_table)

    # 8. Official Disclaimer
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor(BORDER_COLOR_HEX)))
    story.append(Spacer(1, 6))
    disclaimer_box = Table(
        [
            [
                Paragraph(
                    f"<b>Disclaimer:</b> {_p_text(report_data.disclaimer or OFFICIAL_DISCLAIMER)}",
                    styles["disclaimer"],
                )
            ]
        ],
        colWidths=[CONTENT_WIDTH],
    )
    disclaimer_box.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(BORDER_COLOR_HEX)),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(KeepTogether([disclaimer_box]))

    doc.build(
        story,
        onFirstPage=lambda c, d: _draw_page_footer(c, d, report_data),
        onLaterPages=lambda c, d: _draw_page_footer(c, d, report_data),
    )
    pdf_bytes = buffer.getvalue()

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(pdf_bytes)

    return pdf_bytes
