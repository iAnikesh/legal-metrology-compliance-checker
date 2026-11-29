"""python-docx editable Word compliance report generator."""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Optional

from PIL import Image as PILImage, UnidentifiedImageError
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from .templates.report_schema import OFFICIAL_DISCLAIMER, ReportData
from .templates.styles import get_status_hex, sanitize_for_xml

logger = logging.getLogger(__name__)


def _hex_to_rgb_color(hex_str: str) -> RGBColor:
    cleaned = hex_str.lstrip("#")
    if len(cleaned) != 6:
        return RGBColor(15, 23, 42)
    return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _shade_cell(cell, fill_hex: str) -> None:
    clean_hex = fill_hex.lstrip("#")
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{clean_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 110, right: int = 110) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table, border_hex: str = "CBD5E1") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'</w:tblBorders>'
    )
    tbl_pr.append(borders)


def _mark_header_row(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))
    tr_pr.append(OxmlElement("w:cantSplit"))


def _write_cell(
    cell,
    text: object,
    *,
    bold: bool = False,
    font_size: float = 9.0,
    color_hex: str = "#0F172A",
    fill_hex: Optional[str] = None,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
) -> None:
    cell.text = ""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    _set_cell_margins(cell)
    if fill_hex:
        _shade_cell(cell, fill_hex)
    para = cell.paragraphs[0]
    para.alignment = align
    para.paragraph_format.space_before = Pt(0)
    para.paragraph_format.space_after = Pt(0)
    safe = sanitize_for_xml(text) or "-"
    run = para.add_run(safe)
    run.font.name = "Calibri"
    run.font.size = Pt(font_size)
    run.bold = bold
    run.font.color.rgb = _hex_to_rgb_color(color_hex)


def _add_section_heading(doc: Document, title: str) -> None:
    heading = doc.add_heading(sanitize_for_xml(title), level=2)
    heading.paragraph_format.space_before = Pt(12)
    heading.paragraph_format.space_after = Pt(4)
    for run in heading.runs:
        run.font.name = "Calibri"
        run.font.size = Pt(12)
        run.font.bold = True
        run.font.color.rgb = _hex_to_rgb_color("#0F172A")


def _add_scaled_picture(
    paragraph,
    image_bytes: Optional[bytes],
    max_width_in: float = 3.0,
    max_height_in: float = 3.6,
) -> bool:
    if not image_bytes:
        return False
    try:
        with PILImage.open(io.BytesIO(image_bytes)) as img:
            w, h = img.size
        if w <= 0 or h <= 0:
            return False
        aspect = float(h) / float(w)
        width_in = max_width_in
        height_in = width_in * aspect
        if height_in > max_height_in:
            height_in = max_height_in
            width_in = height_in / aspect
        run = paragraph.add_run()
        run.add_picture(io.BytesIO(image_bytes), width=Inches(width_in))
        return True
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Skipping corrupt image in DOCX generation: %s", exc)
        return False


def generate_docx_report(
    report_data: ReportData,
    output_path: str | Path | None = None,
) -> bytes:
    """Generate an editable Word (.docx) compliance inspection report and return its bytes."""
    doc = Document()

    # Configure A4 page margins
    for section in doc.sections:
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10)

    # 1. Header
    title_para = doc.add_heading(sanitize_for_xml(report_data.header.application_name), level=1)
    for run in title_para.runs:
        run.font.name = "Calibri"
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = _hex_to_rgb_color("#0F172A")

    sub_para = doc.add_paragraph()
    sub_para.paragraph_format.space_after = Pt(6)
    sub_run = sub_para.add_run("Legal Metrology Compliance Inspection Report")
    sub_run.font.size = Pt(10.5)
    sub_run.font.bold = True
    sub_run.font.color.rgb = _hex_to_rgb_color("#475569")

    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(meta_table)
    meta_widths = [Inches(1.15), Inches(2.35), Inches(1.2), Inches(2.27)]
    meta_rows = [
        ("Report ID", report_data.header.report_id, "Inspection Date", report_data.header.inspection_date),
        ("Scan ID", report_data.header.scan_id, "Application", report_data.header.application_name),
    ]
    for r_idx, (k1, v1, k2, v2) in enumerate(meta_rows):
        row = meta_table.rows[r_idx]
        for c_idx, w in enumerate(meta_widths):
            row.cells[c_idx].width = w
        _write_cell(row.cells[0], k1, bold=True, color_hex="#475569", fill_hex="#F8FAFC")
        _write_cell(row.cells[1], v1, fill_hex="#FFFFFF")
        _write_cell(row.cells[2], k2, bold=True, color_hex="#475569", fill_hex="#F8FAFC")
        _write_cell(row.cells[3], v2, fill_hex="#FFFFFF")

    # 2. Product Details
    _add_section_heading(doc, "1. Product Details")
    prod_table = doc.add_table(rows=2, cols=4)
    prod_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(prod_table)
    prod_rows = [
        (
            "Product Name",
            report_data.product.product_name,
            "Brand",
            report_data.product.brand or "Not available",
        ),
        (
            "Category",
            report_data.product.category or "Not specified",
            "Barcode",
            report_data.product.barcode or "Not available",
        ),
    ]
    for r_idx, (k1, v1, k2, v2) in enumerate(prod_rows):
        row = prod_table.rows[r_idx]
        for c_idx, w in enumerate(meta_widths):
            row.cells[c_idx].width = w
        _write_cell(row.cells[0], k1, bold=True, color_hex="#475569", fill_hex="#F8FAFC")
        _write_cell(row.cells[1], v1, bold=(r_idx == 0))
        _write_cell(row.cells[2], k2, bold=True, color_hex="#475569", fill_hex="#F8FAFC")
        _write_cell(row.cells[3], v2)

    # 3. Compliance Summary
    _add_section_heading(doc, "2. Compliance Summary")
    cs = report_data.compliance_summary
    sum_table = doc.add_table(rows=2, cols=4)
    sum_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(sum_table)
    sum_widths = [Inches(2.17), Inches(1.6), Inches(1.6), Inches(1.6)]
    summary_cols = [
        ("OVERALL VERDICT", cs.overall_status, cs.overall_status),
        ("PASS", str(cs.pass_count), "PASS"),
        ("FAIL", str(cs.fail_count), "FAIL"),
        ("NEEDS_REVIEW", str(cs.needs_review_count), "NEEDS_REVIEW"),
    ]
    for c_idx, (label, value, status_token) in enumerate(summary_cols):
        bg = get_status_hex(status_token, "bg_hex")
        fg = get_status_hex(status_token, "hex")
        sum_table.rows[0].cells[c_idx].width = sum_widths[c_idx]
        sum_table.rows[1].cells[c_idx].width = sum_widths[c_idx]
        _write_cell(
            sum_table.rows[0].cells[c_idx],
            label,
            bold=True,
            font_size=8.0,
            color_hex="#475569",
            fill_hex=bg,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )
        _write_cell(
            sum_table.rows[1].cells[c_idx],
            value,
            bold=True,
            font_size=13.0,
            color_hex=fg,
            fill_hex=bg,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )

    # 4. Extracted Declarations
    _add_section_heading(doc, "3. Extracted Declarations")
    if not report_data.declarations:
        p = doc.add_paragraph("No extracted product declarations were recorded for this scan.")
        p.runs[0].italic = True
    else:
        decl_headers = ["Declaration Field", "Extracted Value", "Source Text", "Confidence", "Status"]
        decl_widths = [Inches(1.45), Inches(1.85), Inches(1.82), Inches(0.75), Inches(1.1)]
        decl_table = doc.add_table(rows=1, cols=5)
        decl_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(decl_table)
        _mark_header_row(decl_table.rows[0])
        for i, h_text in enumerate(decl_headers):
            decl_table.rows[0].cells[i].width = decl_widths[i]
            _write_cell(
                decl_table.rows[0].cells[i],
                h_text,
                bold=True,
                font_size=8.5,
                color_hex="#FFFFFF",
                fill_hex="#0F172A",
            )
        for idx, decl in enumerate(report_data.declarations):
            row = decl_table.add_row()
            bg = "#F8FAFC" if idx % 2 == 1 else "#FFFFFF"
            val_display = decl.effective_value or "Not detected"
            if decl.corrected_value and decl.value and decl.corrected_value != decl.value:
                val_display = f"{decl.corrected_value} (Manual; AI: {decl.value})"
            conf_display = f"{round(decl.confidence * 100)}%" if decl.confidence is not None else "-"
            for i, w in enumerate(decl_widths):
                row.cells[i].width = w
            _write_cell(row.cells[0], decl.label, bold=True, fill_hex=bg)
            _write_cell(row.cells[1], val_display, fill_hex=bg)
            _write_cell(row.cells[2], decl.source_text or "-", color_hex="#475569", fill_hex=bg)
            _write_cell(row.cells[3], conf_display, fill_hex=bg)
            _write_cell(
                row.cells[4],
                decl.status,
                bold=True,
                color_hex=get_status_hex(decl.status, "hex"),
                fill_hex=bg,
            )

    # 5. Rule Details
    _add_section_heading(doc, "4. Rule Details")
    if not report_data.rule_results:
        p = doc.add_paragraph("No regulatory rule evaluations were recorded for this scan.")
        p.runs[0].italic = True
    else:
        rule_headers = ["Rule #", "Description", "Version / Eff. Date", "Source", "Result", "Explanation"]
        rule_widths = [Inches(0.95), Inches(1.45), Inches(0.95), Inches(1.12), Inches(0.9), Inches(1.6)]
        rule_table = doc.add_table(rows=1, cols=6)
        rule_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(rule_table)
        _mark_header_row(rule_table.rows[0])
        for i, h_text in enumerate(rule_headers):
            rule_table.rows[0].cells[i].width = rule_widths[i]
            _write_cell(
                rule_table.rows[0].cells[i],
                h_text,
                bold=True,
                font_size=8.5,
                color_hex="#FFFFFF",
                fill_hex="#0F172A",
            )
        for idx, rule in enumerate(report_data.rule_results):
            row = rule_table.add_row()
            bg = "#F8FAFC" if idx % 2 == 1 else "#FFFFFF"
            rule_label = (
                f"{rule.rule_number}"
                if rule.rule_id == "N/A"
                else f"{rule.rule_number} ({rule.rule_id})"
            )
            expl = f"[{rule.field}] {rule.explanation}" if rule.field and rule.explanation else (rule.explanation or "-")
            for i, w in enumerate(rule_widths):
                row.cells[i].width = w
            _write_cell(row.cells[0], rule_label, bold=True, fill_hex=bg)
            _write_cell(row.cells[1], rule.description or "-", fill_hex=bg)
            _write_cell(
                row.cells[2],
                f"v{rule.version} / {rule.effective_date}",
                color_hex="#475569",
                fill_hex=bg,
            )
            _write_cell(row.cells[3], rule.source or "-", color_hex="#475569", fill_hex=bg)
            _write_cell(
                row.cells[4],
                rule.result,
                bold=True,
                color_hex=get_status_hex(rule.result, "hex"),
                fill_hex=bg,
            )
            _write_cell(row.cells[5], expl, fill_hex=bg)

    # 6. Evidence
    _add_section_heading(doc, "5. Evidence")
    if not report_data.evidence_images:
        p = doc.add_paragraph("No product images were available for visual evidence embedding.")
        p.runs[0].italic = True
    else:
        for ev_img in report_data.evidence_images:
            if not ev_img.original_bytes and not ev_img.annotated_bytes:
                continue
            img_table = doc.add_table(rows=2, cols=2)
            img_table.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_table_borders(img_table)
            for c in range(2):
                img_table.rows[0].cells[c].width = Inches(3.48)
                img_table.rows[1].cells[c].width = Inches(3.48)

            orig_p = img_table.rows[0].cells[0].paragraphs[0]
            orig_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_cell_margins(img_table.rows[0].cells[0])
            if not _add_scaled_picture(orig_p, ev_img.original_bytes, max_width_in=3.05, max_height_in=3.4):
                _write_cell(img_table.rows[0].cells[0], "Original image unavailable", align=WD_ALIGN_PARAGRAPH.CENTER)

            ann_p = img_table.rows[0].cells[1].paragraphs[0]
            ann_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_cell_margins(img_table.rows[0].cells[1])
            if not _add_scaled_picture(ann_p, ev_img.annotated_bytes, max_width_in=3.05, max_height_in=3.4):
                _write_cell(img_table.rows[0].cells[1], "Annotated image unavailable", align=WD_ALIGN_PARAGRAPH.CENTER)

            _write_cell(
                img_table.rows[1].cells[0],
                f"Original Image ({ev_img.label})",
                bold=True,
                font_size=8.5,
                color_hex="#334155",
                fill_hex="#F8FAFC",
                align=WD_ALIGN_PARAGRAPH.CENTER,
            )
            _write_cell(
                img_table.rows[1].cells[1],
                f"Annotated Image ({ev_img.label})",
                bold=True,
                font_size=8.5,
                color_hex="#334155",
                fill_hex="#F8FAFC",
                align=WD_ALIGN_PARAGRAPH.CENTER,
            )
            doc.add_paragraph().paragraph_format.space_after = Pt(2)

    if not report_data.bounding_box_evidence:
        p = doc.add_paragraph("No bounding-box coordinates were recorded for this inspection.")
        p.runs[0].italic = True
    else:
        box_headers = ["Field / Rule", "Image ID", "Bounding Box [x1, y1, x2, y2]", "Source Text", "Status"]
        box_widths = [Inches(1.4), Inches(1.3), Inches(1.45), Inches(1.82), Inches(1.0)]
        box_table = doc.add_table(rows=1, cols=5)
        box_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(box_table)
        _mark_header_row(box_table.rows[0])
        for i, h_text in enumerate(box_headers):
            box_table.rows[0].cells[i].width = box_widths[i]
            _write_cell(
                box_table.rows[0].cells[i],
                h_text,
                bold=True,
                font_size=8.5,
                color_hex="#FFFFFF",
                fill_hex="#0F172A",
            )
        for idx, box in enumerate(report_data.bounding_box_evidence):
            row = box_table.add_row()
            bg = "#F8FAFC" if idx % 2 == 1 else "#FFFFFF"
            coords_str = "[" + ", ".join(str(round(v, 1)) for v in box.bounding_box) + "]"
            for i, w in enumerate(box_widths):
                row.cells[i].width = w
            _write_cell(row.cells[0], box.label, bold=True, fill_hex=bg)
            _write_cell(row.cells[1], box.image_id or "-", color_hex="#475569", fill_hex=bg)
            _write_cell(row.cells[2], coords_str, fill_hex=bg)
            _write_cell(row.cells[3], box.source_text or "-", color_hex="#475569", fill_hex=bg)
            _write_cell(
                row.cells[4],
                box.status,
                bold=True,
                color_hex=get_status_hex(box.status, "hex"),
                fill_hex=bg,
            )

    # 7. Ingredient Screening
    _add_section_heading(doc, "6. Ingredient Screening")
    if not report_data.ingredient_screening:
        if report_data.raw_ingredients:
            raw_list = ", ".join(report_data.raw_ingredients)
            p = doc.add_paragraph(
                sanitize_for_xml(
                    f"Extracted ingredients ({raw_list}) did not match restricted or monitored additives in the configured database."
                )
            )
            p.runs[0].italic = True
        else:
            p = doc.add_paragraph("No screened additive records were detected for this scan.")
            p.runs[0].italic = True
    else:
        ing_headers = [
            "Ingredient",
            "INS #",
            "Group",
            "India Status",
            "EU Status",
            "US Status",
            "Source",
            "Verified",
        ]
        ing_widths = [
            Inches(1.0),
            Inches(0.65),
            Inches(0.48),
            Inches(0.9),
            Inches(0.9),
            Inches(1.0),
            Inches(1.24),
            Inches(0.8),
        ]
        ing_table = doc.add_table(rows=1, cols=8)
        ing_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(ing_table)
        _mark_header_row(ing_table.rows[0])
        for i, h_text in enumerate(ing_headers):
            ing_table.rows[0].cells[i].width = ing_widths[i]
            _write_cell(
                ing_table.rows[0].cells[i],
                h_text,
                bold=True,
                font_size=8.0,
                color_hex="#FFFFFF",
                fill_hex="#0F172A",
            )
        for idx, ing in enumerate(report_data.ingredient_screening):
            row = ing_table.add_row()
            bg = "#F8FAFC" if idx % 2 == 1 else "#FFFFFF"
            for i, w in enumerate(ing_widths):
                row.cells[i].width = w
            _write_cell(row.cells[0], ing.name, bold=True, font_size=8.5, fill_hex=bg)
            _write_cell(row.cells[1], ing.ins_number or "-", font_size=8.5, fill_hex=bg)
            _write_cell(row.cells[2], ing.group, bold=True, font_size=8.5, fill_hex=bg)
            _write_cell(
                row.cells[3],
                ing.india_status,
                bold=True,
                font_size=8.0,
                color_hex=get_status_hex(ing.india_status, "hex"),
                fill_hex=bg,
            )
            _write_cell(
                row.cells[4],
                ing.eu_status,
                bold=True,
                font_size=8.0,
                color_hex=get_status_hex(ing.eu_status, "hex"),
                fill_hex=bg,
            )
            _write_cell(
                row.cells[5],
                ing.us_status,
                bold=True,
                font_size=8.0,
                color_hex=get_status_hex(ing.us_status, "hex"),
                fill_hex=bg,
            )
            _write_cell(row.cells[6], ing.source, font_size=8.0, color_hex="#475569", fill_hex=bg)
            _write_cell(row.cells[7], ing.verification_date, font_size=8.0, color_hex="#475569", fill_hex=bg)

    # 8. Disclaimer
    _add_section_heading(doc, "7. Disclaimer")
    disc_table = doc.add_table(rows=1, cols=1)
    disc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(disc_table)
    disc_table.rows[0].cells[0].width = Inches(6.97)
    _write_cell(
        disc_table.rows[0].cells[0],
        report_data.disclaimer or OFFICIAL_DISCLAIMER,
        font_size=9.0,
        color_hex="#334155",
        fill_hex="#F8FAFC",
    )

    out_buf = io.BytesIO()
    doc.save(out_buf)
    docx_bytes = out_buf.getvalue()

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(docx_bytes)

    return docx_bytes
