"""Zero-dependency exporters (CSV, genuine XLSX, and Landscape A4 PDF) for Parul's Hayagriva."""

from __future__ import annotations

import csv
import io
import textwrap
import zipfile
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

from .calculator import calculate_divisions, get_semester_term


def _fmt_num(value: Any) -> str:
    num = float(value or 0)
    return str(int(num)) if num.is_integer() else f"{num:.2f}"


def _build_export_context(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize either a saved snapshot or live calculation payload for export."""
    branch_code = str(payload.get("branch_code") or "FET").strip()
    branch_name = str(payload.get("branch_name") or "Branch").strip()
    faculty_name = str(payload.get("faculty_name") or "FACULTY OF ENGINEERING AND TECHNOLOGY").strip()
    semester_number = int(payload.get("semester_number") or 1)
    term_type = str(payload.get("term_type") or get_semester_term(semester_number)).strip()
    timeline_label = str(payload.get("timeline_label") or "Current Draft").strip()
    effective_date = str(payload.get("effective_date") or "").strip()
    curriculum_title = str(payload.get("curriculum_title") or "None linked").strip()
    curriculum_authority = str(payload.get("curriculum_authority") or "").strip()
    revision_note = str(payload.get("revision_note") or "").strip()

    div_info = payload.get("division_info") or {}
    total_students = int(payload.get("total_students", div_info.get("total_students", 0)))
    division_capacity = max(1, int(payload.get("division_capacity", div_info.get("division_capacity", 60))))
    min_new_div = payload.get("min_new_division_students", div_info.get("min_new_division_students"))
    calc_div = calculate_divisions(
        total_students,
        division_capacity,
        min_new_division_students=int(min_new_div) if min_new_div not in (None, "", 0) else None,
    )
    total_divisions = int(payload.get("total_divisions", div_info.get("total_divisions", calc_div["total_divisions"])))
    distribution_summary = str(div_info.get("distribution_summary") or calc_div["distribution_summary"]).strip()

    subjects = payload.get("subjects") or []
    totals = payload.get("totals") or {
        "total_theory_credits": sum(float(s.get("theory_credits", 0)) for s in subjects),
        "total_lab_credits": sum(float(s.get("lab_credits", 0)) for s in subjects),
        "per_div_theory_hours": payload.get("per_div_theory_hours", sum(float(s.get("theory_hours_per_div", 0)) for s in subjects)),
        "per_div_lab_hours": payload.get("per_div_lab_hours", sum(float(s.get("lab_hours_per_div", 0)) for s in subjects)),
        "per_div_total_hours": payload.get("per_div_total_hours", sum(float(s.get("total_hours_per_div", 0)) for s in subjects)),
        "overall_theory_hours": payload.get("overall_theory_hours", sum(float(s.get("overall_theory_hours", 0)) for s in subjects)),
        "overall_lab_hours": payload.get("overall_lab_hours", sum(float(s.get("overall_lab_hours", 0)) for s in subjects)),
        "overall_total_hours": payload.get("overall_total_hours", sum(float(s.get("overall_total_hours", 0)) for s in subjects)),
    }

    return {
        "faculty_name": faculty_name,
        "branch_code": branch_code,
        "branch_name": branch_name,
        "semester_number": semester_number,
        "term_type": term_type,
        "timeline_label": timeline_label,
        "effective_date": effective_date,
        "curriculum_title": curriculum_title,
        "curriculum_authority": curriculum_authority,
        "revision_note": revision_note,
        "total_students": total_students,
        "division_capacity": division_capacity,
        "total_divisions": total_divisions,
        "distribution_summary": distribution_summary,
        "subjects": subjects,
        "totals": totals,
    }


def export_csv(payload: dict[str, Any]) -> bytes:
    """Export workload report as UTF-8 CSV (with BOM for Excel / Google Sheets)."""
    ctx = _build_export_context(payload)
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["Parul's Hayagriva — Weekly Teaching Workload Report"])
    writer.writerow(["Tagline", "Calculations for Great Academic Experience"])
    writer.writerow(["Faculty", ctx["faculty_name"]])
    writer.writerow(["Branch", f"{ctx['branch_code']} - {ctx['branch_name']}", "Semester", f"Semester {ctx['semester_number']}"])
    writer.writerow(["Timeline", ctx["timeline_label"], "Effective Date", ctx["effective_date"] or "N/A"])
    writer.writerow(["Curriculum Reference", ctx["curriculum_title"], "Authority", ctx["curriculum_authority"] or "N/A"])
    writer.writerow([
        "Students Enrolled",
        ctx["total_students"],
        "Division Capacity",
        ctx["division_capacity"],
        "Total Divisions",
        ctx["total_divisions"],
    ])
    writer.writerow([])

    headers = [
        "S.No",
        "Subject Code",
        "Subject Name",
        "Theory Credits",
        "Lab Credits",
        "Lab Batches / Div",
        "Theory Hrs (1 Div)",
        "Lab Hrs (1 Div)",
        "Individual Total Hrs (1 Div)",
        "Overall Theory Hrs (All Divs)",
        "Overall Lab Hrs (All Divs)",
        "Overall Total Hrs (All Divs)",
    ]
    writer.writerow(headers)

    for idx, s in enumerate(ctx["subjects"], start=1):
        writer.writerow([
            s.get("sno", idx),
            s.get("subject_code", ""),
            s.get("subject_name", ""),
            _fmt_num(s.get("theory_credits", 0)),
            _fmt_num(s.get("lab_credits", 0)),
            int(s.get("lab_batches", 0)),
            _fmt_num(s.get("theory_hours_per_div", 0)),
            _fmt_num(s.get("lab_hours_per_div", 0)),
            _fmt_num(s.get("total_hours_per_div", 0)),
            _fmt_num(s.get("overall_theory_hours", 0)),
            _fmt_num(s.get("overall_lab_hours", 0)),
            _fmt_num(s.get("overall_total_hours", 0)),
        ])

    t = ctx["totals"]
    writer.writerow([
        "",
        "",
        "GRAND TOTAL (PER WEEK)",
        _fmt_num(t.get("total_theory_credits", 0)),
        _fmt_num(t.get("total_lab_credits", 0)),
        "-",
        _fmt_num(t.get("per_div_theory_hours", 0)),
        _fmt_num(t.get("per_div_lab_hours", 0)),
        _fmt_num(t.get("per_div_total_hours", 0)),
        _fmt_num(t.get("overall_theory_hours", 0)),
        _fmt_num(t.get("overall_lab_hours", 0)),
        _fmt_num(t.get("overall_total_hours", 0)),
    ])

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _col_letter(col_idx: int) -> str:
    result = ""
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def _xlsx_cell(row: int, col: int, value: Any, style: int = 0) -> str:
    ref = f"{_col_letter(col)}{row}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    text = escape(str(value or ""))
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t>{text}</t></is></c>'


def export_xlsx(payload: dict[str, Any]) -> bytes:
    """Build a genuine OOXML .xlsx workbook using Python stdlib only."""
    ctx = _build_export_context(payload)
    rows_xml: list[str] = []

    def add_row(r_idx: int, cells: list[tuple[Any, int]], height: float | None = None) -> None:
        ht = f' ht="{height}" customHeight="1"' if height else ""
        cell_xml = "".join(_xlsx_cell(r_idx, c_idx, val, st) for c_idx, (val, st) in enumerate(cells, start=1))
        rows_xml.append(f'<row r="{r_idx}"{ht}>{cell_xml}</row>')

    # Style indices: 0=default, 1=title, 2=subtitle, 3=meta label, 4=table header, 5=data text, 6=data num, 7=totals bold
    add_row(1, [("Parul's Hayagriva — FET Teaching Workload Matrix", 1)], height=26)
    add_row(2, [("Calculations for Great Academic Experience | Weekly Teaching Hours", 2)], height=18)
    add_row(3, [
        ("Faculty:", 3), (ctx["faculty_name"], 0),
        ("Branch:", 3), (f"{ctx['branch_code']} — {ctx['branch_name']}", 0),
        ("Semester:", 3), (f"Semester {ctx['semester_number']}", 0),
    ])
    add_row(4, [
        ("Timeline:", 3), (ctx["timeline_label"], 0),
        ("Effective Date:", 3), (ctx["effective_date"] or "N/A", 0),
        ("Curriculum Ref:", 3), (ctx["curriculum_title"], 0),
    ])
    add_row(5, [
        ("Total Students:", 3), (ctx["total_students"], 6),
        ("Division Capacity:", 3), (ctx["division_capacity"], 6),
        ("Total Divisions:", 3), (ctx["total_divisions"], 7),
    ])
    rows_xml.append('<row r="6"></row>')

    headers = [
        "S.No",
        "Subject Code",
        "Subject Name",
        "Theory Credits",
        "Lab Credits",
        "Lab Batches / Div",
        "Theory Hrs (1 Div)",
        "Lab Hrs (1 Div)",
        "Individual Total Hrs (1 Div)",
        "Overall Theory Hrs (All Divs)",
        "Overall Lab Hrs (All Divs)",
        "Overall Total Hrs (All Divs)",
    ]
    add_row(7, [(h, 4) for h in headers], height=24)

    row_cursor = 8
    for idx, s in enumerate(ctx["subjects"], start=1):
        add_row(
            row_cursor,
            [
                (int(s.get("sno", idx)), 6),
                (s.get("subject_code", ""), 5),
                (s.get("subject_name", ""), 5),
                (float(s.get("theory_credits", 0)), 6),
                (float(s.get("lab_credits", 0)), 6),
                (int(s.get("lab_batches", 0)), 6),
                (float(s.get("theory_hours_per_div", 0)), 6),
                (float(s.get("lab_hours_per_div", 0)), 6),
                (float(s.get("total_hours_per_div", 0)), 6),
                (float(s.get("overall_theory_hours", 0)), 6),
                (float(s.get("overall_lab_hours", 0)), 6),
                (float(s.get("overall_total_hours", 0)), 6),
            ],
        )
        row_cursor += 1

    t = ctx["totals"]
    add_row(
        row_cursor,
        [
            ("", 7),
            ("", 7),
            ("GRAND TOTAL (WEEKLY)", 7),
            (float(t.get("total_theory_credits", 0)), 7),
            (float(t.get("total_lab_credits", 0)), 7),
            ("-", 7),
            (float(t.get("per_div_theory_hours", 0)), 7),
            (float(t.get("per_div_lab_hours", 0)), 7),
            (float(t.get("per_div_total_hours", 0)), 7),
            (float(t.get("overall_theory_hours", 0)), 7),
            (float(t.get("overall_lab_hours", 0)), 7),
            (float(t.get("overall_total_hours", 0)), 7),
        ],
        height=22,
    )

    cols_xml = (
        '<col min="1" max="1" width="8" customWidth="1"/>'
        '<col min="2" max="2" width="14" customWidth="1"/>'
        '<col min="3" max="3" width="32" customWidth="1"/>'
        '<col min="4" max="12" width="17" customWidth="1"/>'
    )
    return _build_xlsx_workbook("Workload Matrix", cols_xml, rows_xml)


def _build_xlsx_workbook(sheet_name: str, cols_xml: str, rows_xml: list[str]) -> bytes:
    """Package rows and column definitions into a valid OOXML .xlsx archive."""
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(rows_xml)}</sheetData>'
        "</worksheet>"
    )

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="5">
    <font><sz val="11"/><name val="Calibri"/><color rgb="FF111827"/></font>
    <font><b/><sz val="15"/><name val="Calibri"/><color rgb="FF0B0E17"/></font>
    <font><i/><sz val="10"/><name val="Calibri"/><color rgb="FF4B5563"/></font>
    <font><b/><sz val="11"/><name val="Calibri"/><color rgb="FFFFFFFF"/></font>
    <font><b/><sz val="11"/><name val="Calibri"/><color rgb="FF0B0E17"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF111827"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE5E7EB"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFD1D5DB"/></left>
      <right style="thin"><color rgb="FFD1D5DB"/></right>
      <top style="thin"><color rgb="FFD1D5DB"/></top>
      <bottom style="thin"><color rgb="FFD1D5DB"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="8">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="3" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
  </cellXfs>
</styleSheet>"""

    content_types_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

    rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    safe_sheet = escape(sheet_name[:31] or "Sheet1")
    workbook_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="{safe_sheet}" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""

    workbook_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return out.getvalue()


def _pdf_escape(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max(1, max_chars - 3)] + "..."


def _wrap_lines(text: str, width: int, max_lines: int = 2) -> list[str]:
    clean = " ".join(str(text or "").split())
    if not clean:
        return [""]
    wrapped = textwrap.wrap(clean, width=width, break_long_words=True)
    if len(wrapped) <= max_lines:
        return wrapped
    clipped = wrapped[:max_lines]
    if len(clipped[-1]) > 3:
        clipped[-1] = clipped[-1][:-3] + "..."
    return clipped


def export_pdf(payload: dict[str, Any]) -> bytes:
    """Generate a spacious, formal Landscape A4 PDF 1.4 workload report."""
    ctx = _build_export_context(payload)
    page_w, page_h = 842, 595  # Landscape A4
    margin = 34
    content_w = page_w - 2 * margin  # 774 pt

    # Column specs summing exactly to 774 pt: (line1, line2, width, align_right)
    col_specs = [
        ("S.No", "", 28, True),
        ("Subject", "Code", 56, False),
        ("Subject Name", "", 176, False),
        ("Theory", "Credits", 46, True),
        ("Lab", "Credits", 42, True),
        ("Lab", "Batches", 48, True),
        ("Theory Hrs", "(1 Div)", 60, True),
        ("Lab Hrs", "(1 Div)", 56, True),
        ("Indiv. Total", "(1 Div)", 62, True),
        ("Overall", "Theory", 66, True),
        ("Overall", "Lab", 64, True),
        ("Overall", "Total Hrs", 70, True),
    ]

    cols: list[tuple[str, str, float, float, bool]] = []
    cx = float(margin)
    for l1, l2, w, align_r in col_specs:
        cols.append((l1, l2, cx, float(w), align_r))
        cx += w

    subjects = ctx["subjects"]
    generated_at = datetime.now().strftime("%d-%b-%Y %H:%M")

    def draw_header(cmds: list[str], is_first_page: bool) -> float:
        # Top Parul Red rule & Official NAAC A++ Crest Block
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 32} {content_w} 6 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 35} {content_w} 2 re f")

        # Crest emblem block matching official Parul University NAAC A++ Logo
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 82} 42 42 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 70} 42 12 re f")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F2 11 Tf {margin + 10} {page_h - 54} Td (Parul) Tj ET")
        cmds.append("0.133 0.133 0.133 rg")
        cmds.append(f"BT /F2 6.2 Tf {margin + 4} {page_h - 66} Td (NAAC A++) Tj ET")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F1 5.5 Tf {margin + 12} {page_h - 78} Td (FET) Tj ET")

        # Title & Tagline
        uni_title = _pdf_escape("PARUL UNIVERSITY  -  FACULTY OF ENGINEERING AND TECHNOLOGY")
        app_sub = _pdf_escape("Parul's Hayagriva  |  Weekly Teaching Hours Workload Report")
        tag_sub = _pdf_escape("Calculations for Great Academic Experience")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F5 12.5 Tf {margin + 52} {page_h - 54} Td ({uni_title}) Tj ET")
        cmds.append("0.106 0.141 0.196 rg")
        cmds.append(f"BT /F2 10.5 Tf {margin + 52} {page_h - 69} Td ({app_sub}) Tj ET")
        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8.5 Tf {margin + 52} {page_h - 81} Td ({tag_sub}) Tj ET")

        gen_str = _pdf_escape(f"Generated: {generated_at}")
        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8 Tf {page_w - margin - 135} {page_h - 54} Td ({gen_str}) Tj ET")

        if not is_first_page:
            cont = _pdf_escape(f"{ctx['branch_code']} - Semester {ctx['semester_number']} (Continued)")
            cmds.append("0.106 0.141 0.196 rg")
            cmds.append(f"BT /F2 9 Tf {page_w - margin - 165} {page_h - 72} Td ({cont}) Tj ET")
            return float(page_h - 96)

        # Full Structured Metadata Panel (2 Columns)
        curr_text = ctx["curriculum_title"]
        if ctx["curriculum_authority"]:
            curr_text = f"{curr_text} ({ctx['curriculum_authority']})"
        curr_lines = _wrap_lines(curr_text, 48, max_lines=2)
        branch_lines = _wrap_lines(f"{ctx['branch_code']} - {ctx['branch_name']}", 48, max_lines=2)
        note_lines = _wrap_lines(ctx["revision_note"] or "None", 92, max_lines=2)

        box_h = 84 + (10 if len(branch_lines) > 1 or len(curr_lines) > 1 else 0) + (12 if ctx["revision_note"] else 0)
        box_bottom = page_h - 92 - box_h

        cmds.append("0.980 0.976 0.965 rg")
        cmds.append(f"{margin} {box_bottom} {content_w} {box_h} re f")
        cmds.append("0.820 0.788 0.725 RG 0.7 w")
        cmds.append(f"{margin} {box_bottom} {content_w} {box_h} re S")

        # Vertical divider between left & right metadata blocks
        mid_x = margin + content_w * 0.50
        cmds.append(f"{mid_x:.1f} {box_bottom + 8} m {mid_x:.1f} {box_bottom + box_h - 8} l S")

        ly = page_h - 108
        cmds.append("0.545 0.118 0.141 rg")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly} Td (ACADEMIC & TIMELINE CONTEXT) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly} Td (COHORT, DIVISIONS & CURRICULUM) Tj ET")

        cmds.append("0.106 0.141 0.196 rg")
        # Left details
        y_l = ly - 15
        for idx_b, b_line in enumerate(branch_lines):
            prefix = "Branch: " if idx_b == 0 else "        "
            cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape(prefix + b_line)}) Tj ET")
            y_l -= 12
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape('Semester: Semester ' + str(ctx['semester_number']) + ' (' + ctx['term_type'] + ')')}) Tj ET")
        y_l -= 12
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape('Timeline Term: ' + ctx['timeline_label'])}) Tj ET")
        y_l -= 12
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape('Effective Date: ' + (ctx['effective_date'] or 'N/A'))}) Tj ET")

        # Right details
        y_r = ly - 15
        cohort_line = (
            f"Students Enrolled: {ctx['total_students']}   |   "
            f"Capacity/Div: {ctx['division_capacity']}   |   "
            f"Total Divisions: {ctx['total_divisions']}"
        )
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape(cohort_line)}) Tj ET")
        y_r -= 12
        cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape('Division Split: ' + ctx['distribution_summary'])}) Tj ET")
        y_r -= 12
        for idx_c, c_line in enumerate(curr_lines):
            prefix = "Curriculum Ref: " if idx_c == 0 else "                "
            cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape(prefix + c_line)}) Tj ET")
            y_r -= 12

        if ctx["revision_note"]:
            cmds.append("0.333 0.376 0.439 rg")
            cmds.append(f"BT /F1 8 Tf {margin + 12} {box_bottom + 10} Td ({_pdf_escape('Revision Note: ' + ' '.join(note_lines))}) Tj ET")

        return float(box_bottom - 14)

    def draw_table_header(cmds: list[str], y_top: float) -> float:
        hdr_h = 30.0
        cmds.append("0.945 0.929 0.894 rg")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re f")
        cmds.append("0.545 0.118 0.141 RG 1.0 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} m {page_w - margin} {y_top - hdr_h:.1f} l S")
        cmds.append("0.773 0.733 0.663 RG 0.6 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re S")

        cmds.append("0.106 0.141 0.196 rg")
        for l1, l2, x, w, align_r in cols:
            if l2:
                x1 = (x + w - 5 - len(l1) * 4.3) if align_r else (x + 4)
                x2 = (x + w - 5 - len(l2) * 4.3) if align_r else (x + 4)
                cmds.append(f"BT /F2 7.6 Tf {x1:.1f} {y_top - 12:.1f} Td ({_pdf_escape(l1)}) Tj ET")
                cmds.append(f"BT /F2 7.6 Tf {x2:.1f} {y_top - 22:.1f} Td ({_pdf_escape(l2)}) Tj ET")
            else:
                x1 = (x + w - 5 - len(l1) * 4.3) if align_r else (x + 4)
                cmds.append(f"BT /F2 7.8 Tf {x1:.1f} {y_top - 17:.1f} Td ({_pdf_escape(l1)}) Tj ET")
        return y_top - hdr_h

    # Paginate cleanly using actual row heights
    pages_cmds: list[list[str]] = []
    cur_cmds: list[str] = []
    y_cursor = draw_header(cur_cmds, is_first_page=True)
    y_cursor = draw_table_header(cur_cmds, y_cursor)
    bottom_limit = 110.0

    for idx, s in enumerate(subjects):
        subj_lines = _wrap_lines(str(s.get("subject_name", "")), 33, max_lines=2)
        row_h = 32.0 if len(subj_lines) > 1 else 23.0

        if y_cursor - row_h < bottom_limit:
            pages_cmds.append(cur_cmds)
            cur_cmds = []
            y_cursor = draw_header(cur_cmds, is_first_page=False)
            y_cursor = draw_table_header(cur_cmds, y_cursor)

        y_cursor -= row_h
        if idx % 2 == 1:
            cur_cmds.append("0.980 0.976 0.965 rg")
            cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {row_h:.1f} re f")

        cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
        cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")

        values = [
            str(s.get("sno", idx + 1)),
            _truncate(str(s.get("subject_code", "")), 9),
            subj_lines,
            _fmt_num(s.get("theory_credits", 0)),
            _fmt_num(s.get("lab_credits", 0)),
            str(int(s.get("lab_batches", 0))),
            _fmt_num(s.get("theory_hours_per_div", 0)),
            _fmt_num(s.get("lab_hours_per_div", 0)),
            _fmt_num(s.get("total_hours_per_div", 0)),
            _fmt_num(s.get("overall_theory_hours", 0)),
            _fmt_num(s.get("overall_lab_hours", 0)),
            _fmt_num(s.get("overall_total_hours", 0)),
        ]

        text_top_y = y_cursor + row_h - 14.5
        for col_idx, (val, (_, _, x, w, align_r)) in enumerate(zip(values, cols)):
            if col_idx == 2:
                cur_cmds.append("0.106 0.141 0.196 rg")
                for line_i, line_txt in enumerate(val):
                    cur_cmds.append(
                        f"BT /F1 8.3 Tf {x + 4:.1f} {text_top_y - line_i * 11:.1f} Td ({_pdf_escape(line_txt)}) Tj ET"
                    )
            else:
                txt = str(val)
                if col_idx == 11:
                    cur_cmds.append("0.545 0.118 0.141 rg")
                    font_ref = "/F2"
                elif align_r:
                    cur_cmds.append("0.106 0.141 0.196 rg")
                    font_ref = "/F3"
                else:
                    cur_cmds.append("0.333 0.376 0.439 rg")
                    font_ref = "/F3"
                tx = (x + w - 5 - len(txt) * 4.9) if align_r else (x + 4)
                cur_cmds.append(f"BT {font_ref} 8.3 Tf {tx:.1f} {y_cursor + (row_h - 8) / 2:.1f} Td ({_pdf_escape(txt)}) Tj ET")

    # Ensure Grand Total + Executive Summary fit on the final page
    if y_cursor - 90 < 48:
        pages_cmds.append(cur_cmds)
        cur_cmds = []
        y_cursor = draw_header(cur_cmds, is_first_page=False)
        y_cursor = draw_table_header(cur_cmds, y_cursor)

    # Grand Total Row
    tot_h = 26.0
    y_cursor -= tot_h
    cur_cmds.append("0.976 0.937 0.941 rg")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re f")
    cur_cmds.append("0.545 0.118 0.141 RG 1.1 w")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re S")

    t = ctx["totals"]
    tot_vals = [
        "",
        "",
        "GRAND TOTAL (PER WEEK)",
        _fmt_num(t.get("total_theory_credits", 0)),
        _fmt_num(t.get("total_lab_credits", 0)),
        "-",
        _fmt_num(t.get("per_div_theory_hours", 0)),
        _fmt_num(t.get("per_div_lab_hours", 0)),
        _fmt_num(t.get("per_div_total_hours", 0)),
        _fmt_num(t.get("overall_theory_hours", 0)),
        _fmt_num(t.get("overall_lab_hours", 0)),
        _fmt_num(t.get("overall_total_hours", 0)),
    ]
    for col_idx, (val, (_, _, x, w, align_r)) in enumerate(zip(tot_vals, cols)):
        if not val:
            continue
        cur_cmds.append("0.545 0.118 0.141 rg" if col_idx == 11 else "0.106 0.141 0.196 rg")
        tx = (x + w - 5 - len(val) * 5.0) if align_r else (x + 4)
        cur_cmds.append(f"BT /F2 8.5 Tf {tx:.1f} {y_cursor + 9:.1f} Td ({_pdf_escape(val)}) Tj ET")

    # Executive Summary Strip below table
    sum_h = 38.0
    y_sum = y_cursor - 12 - sum_h
    cur_cmds.append("0.984 0.965 0.922 rg")
    cur_cmds.append(f"{margin} {y_sum:.1f} {content_w} {sum_h:.1f} re f")
    cur_cmds.append("0.714 0.525 0.173 RG 0.8 w")
    cur_cmds.append(f"{margin} {y_sum:.1f} {content_w} {sum_h:.1f} re S")

    summary_line_1 = (
        f"WEEKLY WORKLOAD SUMMARY   |   "
        f"Per Division: {_fmt_num(t.get('per_div_theory_hours', 0))} Theory + "
        f"{_fmt_num(t.get('per_div_lab_hours', 0))} Lab = "
        f"{_fmt_num(t.get('per_div_total_hours', 0))} hrs/wk/div"
    )
    summary_line_2 = (
        f"Across All {ctx['total_divisions']} Divisions:   "
        f"Overall Theory = {_fmt_num(t.get('overall_theory_hours', 0))} hrs/wk   |   "
        f"Overall Lab = {_fmt_num(t.get('overall_lab_hours', 0))} hrs/wk   |   "
        f"GRAND OVERALL WORKLOAD = {_fmt_num(t.get('overall_total_hours', 0))} hrs/wk"
    )
    cur_cmds.append("0.106 0.141 0.196 rg")
    cur_cmds.append(f"BT /F2 8.5 Tf {margin + 12} {y_sum + 23:.1f} Td ({_pdf_escape(summary_line_1)}) Tj ET")
    cur_cmds.append("0.545 0.118 0.141 rg")
    cur_cmds.append(f"BT /F2 9 Tf {margin + 12} {y_sum + 9:.1f} Td ({_pdf_escape(summary_line_2)}) Tj ET")

    pages_cmds.append(cur_cmds)

    total_pages = len(pages_cmds)
    page_streams: list[str] = []
    for p_idx, cmds in enumerate(pages_cmds, start=1):
        cmds.append("0.820 0.788 0.725 RG 0.5 w")
        cmds.append(f"{margin} 38 m {page_w - margin} 38 l S")
        cmds.append("0.333 0.376 0.439 rg")
        footer = (
            "Parul University (FET) - Parul's Hayagriva   |   "
            "Rules: 1 Theory Credit = 1 Hr/Wk/Div, 1 Lab Credit = 2 Hrs/Wk/Batch   |   "
            f"Page {p_idx} of {total_pages}"
        )
        cmds.append(f"BT /F1 8 Tf {margin} 24 Td ({_pdf_escape(footer)}) Tj ET")
        page_streams.append("\n".join(cmds))

    return _assemble_pdf(page_streams, page_w, page_h)


def _assemble_pdf(page_streams: list[str], page_w: int, page_h: int) -> bytes:
    """Assemble PDF 1.4 page streams with standard Type1 Helvetica, Courier, and Times fonts."""
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold, 5: F3 Courier, 6: F4 Times-Roman, 7: F5 Times-Bold
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_ids = [8 + i * 2 for i in range(len(page_streams))]
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_streams)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")
    objects.append(b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n")
    objects.append(b"6 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman >>\nendobj\n")
    objects.append(b"7 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold >>\nendobj\n")

    for idx, stream_str in enumerate(page_streams):
        page_id = 8 + idx * 2
        content_id = page_id + 1
        stream_bytes = stream_str.encode("latin-1", errors="replace")
        page_obj = (
            f"{page_id} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w} {page_h}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R /F4 6 0 R /F5 7 0 R >> >> "
            f"/Contents {content_id} 0 R >>\n"
            "endobj\n"
        ).encode("ascii")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))

    buf.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buf.getvalue()


def _faculty_summary(members: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {
        "Professor": 0,
        "Associate Professor": 0,
        "Assistant Professor": 0,
        "Technical Trainer": 0,
        "Lecturer":0,
    }
    total_hours = 0.0
    for m in members:
        desig = str(m.get("designation") or "")
        if desig in counts:
            counts[desig] += 1
        total_hours += float(m.get("workload_hours") or 0)
    return {
        "total_staff": len(members),
        "total_hours": round(total_hours, 2),
        "counts": counts,
    }


def export_faculty_xlsx(branch: dict[str, Any], members: list[dict[str, Any]]) -> bytes:
    """Export department Faculty Meta roster as a genuine .xlsx Excel workbook."""
    summary = _faculty_summary(members)
    counts = summary["counts"]
    rows_xml: list[str] = []

    def add_row(r_idx: int, cells: list[tuple[Any, int]], height: float | None = None) -> None:
        ht = f' ht="{height}" customHeight="1"' if height else ""
        cell_xml = "".join(_xlsx_cell(r_idx, c_idx, val, st) for c_idx, (val, st) in enumerate(cells, start=1))
        rows_xml.append(f'<row r="{r_idx}"{ht}>{cell_xml}</row>')

    add_row(1, [("Parul's Hayagriva — Department Faculty Meta Roster", 1)], height=26)
    add_row(2, [("Parul University | Faculty of Engineering and Technology (FET)", 2)], height=18)
    add_row(3, [
        ("Department:", 3), (f"{branch['code']} — {branch['name']}", 0),
        ("Category:", 3), (branch.get("category", "FET"), 0),
        ("Level:", 3), (branch.get("programme_level", "B.Tech"), 0),
    ])
    add_row(4, [
        ("Total Faculty:", 3), (summary["total_staff"], 6),
        ("Total Weekly Hours:", 3), (summary["total_hours"], 7),
        ("Generated:", 3), (datetime.now().strftime("%d-%b-%Y %H:%M"), 0),
    ])
    add_row(5, [
    ("Professors:", 3), (counts["Professor"], 6),
    ("Associate Professors:", 3), (counts["Associate Professor"], 6),
    ("Asst. Prof / Trainers / Lecturers:", 3),
    (f"{counts['Assistant Professor']} / {counts['Technical Trainer']} / {counts['Lecturer']}", 0),
])
    rows_xml.append('<row r="6"></row>')

    headers = [
        "S.No",
        "Designation",
        "Faculty Name",
        "MIS ID",
        "Workload Hours (Hrs/Wk)",
        "Remarks",
    ]
    add_row(7, [(h, 4) for h in headers], height=24)

    row_cursor = 8
    for idx, m in enumerate(members, start=1):
        add_row(
            row_cursor,
            [
                (idx, 6),
                (m.get("designation", ""), 5),
                (m.get("name", ""), 5),
                (m.get("mis_id", ""), 5),
                (float(m.get("workload_hours", 0) or 0), 6),
                (m.get("remarks", "") or "—", 5),
            ],
        )
        row_cursor += 1

    add_row(
        row_cursor,
        [
            ("", 7),
            ("TOTAL", 7),
            (f"{summary['total_staff']} Faculty Member(s)", 7),
            ("", 7),
            (summary["total_hours"], 7),
            ("", 7),
        ],
        height=22,
    )

    cols_xml = (
        '<col min="1" max="1" width="8" customWidth="1"/>'
        '<col min="2" max="2" width="24" customWidth="1"/>'
        '<col min="3" max="3" width="30" customWidth="1"/>'
        '<col min="4" max="4" width="16" customWidth="1"/>'
        '<col min="5" max="5" width="22" customWidth="1"/>'
        '<col min="6" max="6" width="34" customWidth="1"/>'
    )
    sheet_label = f"{branch['code']} Faculty"
    return _build_xlsx_workbook(sheet_label, cols_xml, rows_xml)


def export_faculty_pdf(branch: dict[str, Any], members: list[dict[str, Any]]) -> bytes:
    """Export department Faculty Meta roster as a Landscape A4 PDF 1.4 report."""
    summary = _faculty_summary(members)
    counts = summary["counts"]
    page_w, page_h = 842, 595  # Landscape A4
    margin = 34
    content_w = page_w - 2 * margin  # 774 pt
    generated_at = datetime.now().strftime("%d-%b-%Y %H:%M")

    # Columns summing to 774 pt: (label, width, align_right)
    col_specs = [
        ("S.No", 36, True),
        ("Designation", 140, False),
        ("Faculty Name", 190, False),
        ("MIS ID", 96, False),
        ("Workload Hrs/Wk", 102, True),
        ("Remarks", 210, False),
    ]
    cols: list[tuple[str, float, float, bool]] = []
    cx = float(margin)
    for label, w, align_r in col_specs:
        cols.append((label, cx, float(w), align_r))
        cx += w

    def draw_header(cmds: list[str], is_first_page: bool) -> float:
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 32} {content_w} 6 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 35} {content_w} 2 re f")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 82} 42 42 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 70} 42 12 re f")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F2 11 Tf {margin + 10} {page_h - 54} Td (Parul) Tj ET")
        cmds.append("0.133 0.133 0.133 rg")
        cmds.append(f"BT /F2 6.2 Tf {margin + 4} {page_h - 66} Td (NAAC A++) Tj ET")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F1 5.5 Tf {margin + 12} {page_h - 78} Td (FET) Tj ET")

        uni_title = _pdf_escape("PARUL UNIVERSITY  -  FACULTY OF ENGINEERING AND TECHNOLOGY")
        app_sub = _pdf_escape("Parul's Hayagriva  |  Department Faculty Meta & Workload Roster")
        tag_sub = _pdf_escape("Calculations for Great Academic Experience")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F5 12.5 Tf {margin + 52} {page_h - 54} Td ({uni_title}) Tj ET")
        cmds.append("0.106 0.141 0.196 rg")
        cmds.append(f"BT /F2 10.5 Tf {margin + 52} {page_h - 69} Td ({app_sub}) Tj ET")
        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8.5 Tf {margin + 52} {page_h - 81} Td ({tag_sub}) Tj ET")

        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8 Tf {page_w - margin - 135} {page_h - 54} Td ({_pdf_escape('Generated: ' + generated_at)}) Tj ET")

        if not is_first_page:
            cont = _pdf_escape(f"{branch['code']} - Faculty Meta Roster (Continued)")
            cmds.append("0.106 0.141 0.196 rg")
            cmds.append(f"BT /F2 9 Tf {page_w - margin - 185} {page_h - 72} Td ({cont}) Tj ET")
            return float(page_h - 96)

        box_h = 74.0
        box_bottom = page_h - 92 - box_h
        cmds.append("0.980 0.976 0.965 rg")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re f")
        cmds.append("0.820 0.788 0.725 RG 0.7 w")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re S")

        mid_x = margin + content_w * 0.52
        cmds.append(f"{mid_x:.1f} {box_bottom + 8:.1f} m {mid_x:.1f} {box_bottom + box_h - 8:.1f} l S")

        ly = page_h - 108
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly} Td (DEPARTMENT PROFILE) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly} Td (FACULTY STRENGTH & WORKLOAD CAPACITY) Tj ET")

        cmds.append("0.106 0.141 0.196 rg")
        dept_lines = _wrap_lines(f"{branch['code']} - {branch['name']}", 48, max_lines=2)
        y_l = ly - 15
        for idx_d, d_line in enumerate(dept_lines):
            prefix = "Department: " if idx_d == 0 else "            "
            cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape(prefix + d_line)}) Tj ET")
            y_l -= 12
        cat_line = f"Category: {branch.get('category', 'FET')}   |   Level: {branch.get('programme_level', 'B.Tech')}"
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_l} Td ({_pdf_escape(cat_line)}) Tj ET")

        y_r = ly - 15
        tot_line = f"Total Faculty: {summary['total_staff']}   |   Total Workload Capacity: {_fmt_num(summary['total_hours'])} hrs/wk"
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape(tot_line)}) Tj ET")
        y_r -= 13
        desig_line_1 = f"Professors: {counts['Professor']}   |   Associate Professors: {counts['Associate Professor']}"
        desig_line_2 = f"Assistant Professors: {counts['Assistant Professor']}   |   Technical Trainers: {counts['Technical Trainer']} | Lecturers: {counts['Lecturer']}"
        cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape(desig_line_1)}) Tj ET")
        y_r -= 12
        cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {y_r} Td ({_pdf_escape(desig_line_2)}) Tj ET")

        return float(box_bottom - 14)

    def draw_table_header(cmds: list[str], y_top: float) -> float:
        hdr_h = 26.0
        cmds.append("0.945 0.929 0.894 rg")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re f")
        cmds.append("0.890 0.118 0.235 RG 1.0 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} m {page_w - margin} {y_top - hdr_h:.1f} l S")
        cmds.append("0.773 0.733 0.663 RG 0.6 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re S")

        cmds.append("0.106 0.141 0.196 rg")
        for label, x, w, align_r in cols:
            tx = (x + w - 6 - len(label) * 4.5) if align_r else (x + 6)
            cmds.append(f"BT /F2 8.2 Tf {tx:.1f} {y_top - 16:.1f} Td ({_pdf_escape(label)}) Tj ET")
        return y_top - hdr_h

    pages_cmds: list[list[str]] = []
    cur_cmds: list[str] = []
    y_cursor = draw_header(cur_cmds, is_first_page=True)
    y_cursor = draw_table_header(cur_cmds, y_cursor)
    bottom_limit = 96.0

    if not members:
        y_cursor -= 26.0
        cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
        cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")
        cur_cmds.append("0.333 0.376 0.439 rg")
        cur_cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_cursor + 9:.1f} Td (No faculty members recorded for this department yet.) Tj ET")
    else:
        for idx, m in enumerate(members, start=1):
            name_lines = _wrap_lines(str(m.get("name", "")), 34, max_lines=2)
            rem_lines = _wrap_lines(str(m.get("remarks", "") or "—"), 38, max_lines=2)
            max_l = max(len(name_lines), len(rem_lines))
            row_h = 32.0 if max_l > 1 else 23.0

            if y_cursor - row_h < bottom_limit:
                pages_cmds.append(cur_cmds)
                cur_cmds = []
                y_cursor = draw_header(cur_cmds, is_first_page=False)
                y_cursor = draw_table_header(cur_cmds, y_cursor)

            y_cursor -= row_h
            if idx % 2 == 0:
                cur_cmds.append("0.980 0.976 0.965 rg")
                cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {row_h:.1f} re f")

            cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
            cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")

            vals = [
                str(idx),
                _truncate(str(m.get("designation", "")), 24),
                name_lines,
                _truncate(str(m.get("mis_id", "")), 16),
                f"{_fmt_num(m.get('workload_hours', 0))} hrs",
                rem_lines,
            ]
            top_y = y_cursor + row_h - 14.5
            for c_i, (val, (_, x, w, align_r)) in enumerate(zip(vals, cols)):
                if isinstance(val, list):
                    cur_cmds.append("0.106 0.141 0.196 rg")
                    for l_i, line_txt in enumerate(val):
                        cur_cmds.append(f"BT /F1 8.3 Tf {x + 6:.1f} {top_y - l_i * 11:.1f} Td ({_pdf_escape(line_txt)}) Tj ET")
                else:
                    txt = str(val)
                    if c_i == 4:
                        cur_cmds.append("0.890 0.118 0.235 rg")
                        font_ref = "/F2"
                    elif c_i in (0, 3):
                        cur_cmds.append("0.106 0.141 0.196 rg")
                        font_ref = "/F3"
                    else:
                        cur_cmds.append("0.106 0.141 0.196 rg")
                        font_ref = "/F2"
                    tx = (x + w - 6 - len(txt) * 4.9) if align_r else (x + 6)
                    cur_cmds.append(f"BT {font_ref} 8.3 Tf {tx:.1f} {y_cursor + (row_h - 8) / 2:.1f} Td ({_pdf_escape(txt)}) Tj ET")

    if y_cursor - 42 < 48:
        pages_cmds.append(cur_cmds)
        cur_cmds = []
        y_cursor = draw_header(cur_cmds, is_first_page=False)
        y_cursor = draw_table_header(cur_cmds, y_cursor)

    tot_h = 26.0
    y_cursor -= tot_h
    cur_cmds.append("0.976 0.937 0.941 rg")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re f")
    cur_cmds.append("0.890 0.118 0.235 RG 1.1 w")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re S")

    cur_cmds.append("0.106 0.141 0.196 rg")
    cur_cmds.append(f"BT /F2 8.6 Tf {cols[1][1] + 6:.1f} {y_cursor + 9:.1f} Td ({_pdf_escape('DEPARTMENT TOTAL')}) Tj ET")
    cur_cmds.append(f"BT /F2 8.6 Tf {cols[2][1] + 6:.1f} {y_cursor + 9:.1f} Td ({_pdf_escape(str(summary['total_staff']) + ' Faculty Member(s)')}) Tj ET")
    tot_hrs_txt = f"{_fmt_num(summary['total_hours'])} hrs"
    cur_cmds.append("0.890 0.118 0.235 rg")
    cur_cmds.append(
        f"BT /F2 8.8 Tf {cols[4][1] + cols[4][2] - 6 - len(tot_hrs_txt) * 5.0:.1f} {y_cursor + 9:.1f} Td ({_pdf_escape(tot_hrs_txt)}) Tj ET"
    )

    pages_cmds.append(cur_cmds)
    total_pages = len(pages_cmds)
    page_streams: list[str] = []
    for p_idx, cmds in enumerate(pages_cmds, start=1):
        cmds.append("0.820 0.788 0.725 RG 0.5 w")
        cmds.append(f"{margin} 38 m {page_w - margin} 38 l S")
        cmds.append("0.333 0.376 0.439 rg")
        footer = (
            f"Parul University (FET) - Parul's Hayagriva   |   "
            f"Department Faculty Meta ({branch['code']})   |   "
            f"Page {p_idx} of {total_pages}"
        )
        cmds.append(f"BT /F1 8 Tf {margin} 24 Td ({_pdf_escape(footer)}) Tj ET")
        page_streams.append("\n".join(cmds))

    return _assemble_pdf(page_streams, page_w, page_h)


def _fmt_signed_hours(value: Any) -> str:
    num = float(value or 0)
    if abs(num) < 0.005:
        return "0"
    formatted = _fmt_num(abs(num))
    return f"+{formatted}" if num > 0 else f"-{formatted}"


def export_overview_xlsx(overview: dict[str, Any]) -> bytes:
    """Export FET Institution-Wide Department Workload vs. Faculty Capacity report as .xlsx."""
    term_label = str(overview.get("term_type") or "Odd Term")
    groups = overview.get("department_groups") or []
    semesters = overview.get("latest_semesters") or []
    rows_xml: list[str] = []

    def add_row(r_idx: int, cells: list[tuple[Any, int]], height: float | None = None) -> None:
        ht = f' ht="{height}" customHeight="1"' if height else ""
        cell_xml = "".join(_xlsx_cell(r_idx, c_idx, val, st) for c_idx, (val, st) in enumerate(cells, start=1))
        rows_xml.append(f'<row r="{r_idx}"{ht}>{cell_xml}</row>')

    grand_diff = float(overview.get("grand_difference_hours", 0))
    grand_status = "Surplus" if grand_diff > 0 else ("Shortage" if grand_diff < 0 else "Balanced")

    add_row(1, [(f"Parul's Hayagriva — FET Workload vs. Faculty Capacity ({term_label})", 1)], height=26)
    add_row(2, [("Parul University | Faculty of Engineering and Technology (FET) | Grouped Department Summary", 2)], height=18)
    add_row(3, [
        ("Term Filter:", 3), (term_label, 0),
        ("Active Departments:", 3), (int(overview.get("active_department_count", len(groups))), 6),
        ("Configured Sems:", 3), (int(overview.get("configured_branch_semesters", len(semesters))), 6),
        ("Generated:", 3), (datetime.now().strftime("%d-%b-%Y %H:%M"), 0),
    ])
    add_row(4, [
        ("Grand Workload (Hrs/Wk):", 3), (float(overview.get("overall_total_hours", 0)), 7),
        ("Faculty Capacity (Hrs/Wk):", 3), (float(overview.get("total_faculty_capacity_hours", 0)), 7),
        ("Net Balance (Cap - Load):", 3), (_fmt_signed_hours(grand_diff), 7),
        ("Status:", 3), (grand_status, 0),
    ])
    rows_xml.append('<row r="5"></row>')

    add_row(6, [("SECTION 1: DEPARTMENT-WISE GRAND WORKLOAD VS. FACULTY WORK CAPACITY", 3)], height=20)
    dept_headers = [
        "S.No",
        "Code",
        "Department Name",
        "Semesters",
        "Students",
        "Divisions",
        "Theory Hrs/Wk",
        "Lab Hrs/Wk",
        "Grand Workload",
        "Faculty Staff",
        "Work Capacity",
        "Diff (Cap - Load)",
        "Status",
    ]
    add_row(7, [(h, 4) for h in dept_headers], height=24)

    r_cur = 8
    for idx, g in enumerate(groups, start=1):
        add_row(
            r_cur,
            [
                (idx, 6),
                (g.get("branch_code", ""), 5),
                (g.get("branch_name", ""), 5),
                (g.get("semester_labels", ""), 5),
                (int(g.get("total_students", 0)), 6),
                (int(g.get("total_divisions", 0)), 6),
                (float(g.get("overall_theory_hours", 0)), 6),
                (float(g.get("overall_lab_hours", 0)), 6),
                (float(g.get("overall_total_hours", 0)), 6),
                (int(g.get("faculty_count", 0)), 6),
                (float(g.get("faculty_capacity_hours", 0)), 6),
                (_fmt_signed_hours(g.get("difference_hours", 0)), 6),
                (g.get("capacity_status", "Balanced"), 5),
            ],
        )
        r_cur += 1

    add_row(
        r_cur,
        [
            ("", 7),
            ("TOTAL", 7),
            (f"{len(groups)} Department(s)", 7),
            (f"{len(semesters)} Sem(s)", 7),
            (int(overview.get("total_students", 0)), 7),
            (int(overview.get("total_divisions", 0)), 7),
            (float(overview.get("overall_theory_hours", 0)), 7),
            (float(overview.get("overall_lab_hours", 0)), 7),
            (float(overview.get("overall_total_hours", 0)), 7),
            (int(overview.get("total_faculty_count", 0)), 7),
            (float(overview.get("total_faculty_capacity_hours", 0)), 7),
            (_fmt_signed_hours(grand_diff), 7),
            (grand_status, 7),
        ],
        height=22,
    )
    r_cur += 2

    add_row(r_cur, [("SECTION 2: SEMESTER-WISE WORKLOAD BREAKDOWN (GROUPED BY DEPARTMENT)", 3)], height=20)
    r_cur += 1
    sem_headers = [
        "Code",
        "Department Name",
        "Semester",
        "Term",
        "Timeline",
        "Curriculum Ref",
        "Students",
        "Divisions",
        "Per-Div Hrs",
        "Overall Theory",
        "Overall Lab",
        "Overall Total",
    ]
    add_row(r_cur, [(h, 4) for h in sem_headers], height=24)
    r_cur += 1

    for g in groups:
        for s in g.get("semesters", []):
            add_row(
                r_cur,
                [
                    (s.get("branch_code", ""), 5),
                    (s.get("branch_name", ""), 5),
                    (f"Sem {s.get('semester_number', '')}", 5),
                    (s.get("term_type", term_label), 5),
                    (s.get("timeline_label", ""), 5),
                    (s.get("curriculum_title") or "—", 5),
                    (int(s.get("total_students", 0)), 6),
                    (int(s.get("total_divisions", 0)), 6),
                    (float(s.get("per_div_total_hours", 0)), 6),
                    (float(s.get("overall_theory_hours", 0)), 6),
                    (float(s.get("overall_lab_hours", 0)), 6),
                    (float(s.get("overall_total_hours", 0)), 6),
                ],
            )
            r_cur += 1

    cols_xml = (
        '<col min="1" max="1" width="8" customWidth="1"/>'
        '<col min="2" max="2" width="14" customWidth="1"/>'
        '<col min="3" max="3" width="32" customWidth="1"/>'
        '<col min="4" max="4" width="18" customWidth="1"/>'
        '<col min="5" max="13" width="16" customWidth="1"/>'
    )
    sheet_name = f"FET {term_label}"
    return _build_xlsx_workbook(sheet_name, cols_xml, rows_xml)


def export_overview_pdf(overview: dict[str, Any]) -> bytes:
    """Export FET Department-Grouped Workload vs. Faculty Capacity report as Landscape A4 PDF."""
    term_label = str(overview.get("term_type") or "Odd Term")
    groups = overview.get("department_groups") or []
    page_w, page_h = 842, 595  # Landscape A4
    margin = 34
    content_w = page_w - 2 * margin  # 774 pt
    generated_at = datetime.now().strftime("%d-%b-%Y %H:%M")

    # Department Comparison Columns summing to 774 pt: (line1, line2, width, align_right)
    col_specs = [
        ("S.No", "", 28, True),
        ("Code", "", 54, False),
        ("Department Name", "", 166, False),
        ("Semesters", "Grouped", 78, False),
        ("Stud.", "/ Divs", 64, True),
        ("Theory", "Hrs/Wk", 56, True),
        ("Lab", "Hrs/Wk", 54, True),
        ("Grand", "Workload", 66, True),
        ("Faculty", "Cap. Hrs", 66, True),
        ("Difference", "(Cap-Load)", 74, True),
        ("Status", "", 68, False),
    ]
    cols: list[tuple[str, str, float, float, bool]] = []
    cx = float(margin)
    for l1, l2, w, align_r in col_specs:
        cols.append((l1, l2, cx, float(w), align_r))
        cx += w

    grand_diff = float(overview.get("grand_difference_hours", 0))
    grand_status = "Surplus" if grand_diff > 0 else ("Shortage" if grand_diff < 0 else "Balanced")

    def draw_header(cmds: list[str], is_first_page: bool) -> float:
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 32} {content_w} 6 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 35} {content_w} 2 re f")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 82} 42 42 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 70} 42 12 re f")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F2 11 Tf {margin + 10} {page_h - 54} Td (Parul) Tj ET")
        cmds.append("0.133 0.133 0.133 rg")
        cmds.append(f"BT /F2 6.2 Tf {margin + 4} {page_h - 66} Td (NAAC A++) Tj ET")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F1 5.5 Tf {margin + 12} {page_h - 78} Td (FET) Tj ET")

        uni_title = _pdf_escape("PARUL UNIVERSITY  -  FACULTY OF ENGINEERING AND TECHNOLOGY")
        app_sub = _pdf_escape(f"Parul's Hayagriva  |  FET Workload vs. Faculty Capacity ({term_label})")
        tag_sub = _pdf_escape("Calculations for Great Academic Experience")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F5 12.5 Tf {margin + 52} {page_h - 54} Td ({uni_title}) Tj ET")
        cmds.append("0.106 0.141 0.196 rg")
        cmds.append(f"BT /F2 10.5 Tf {margin + 52} {page_h - 69} Td ({app_sub}) Tj ET")
        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8.5 Tf {margin + 52} {page_h - 81} Td ({tag_sub}) Tj ET")

        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8 Tf {page_w - margin - 135} {page_h - 54} Td ({_pdf_escape('Generated: ' + generated_at)}) Tj ET")

        if not is_first_page:
            cont = _pdf_escape(f"FET Overview - {term_label} (Continued)")
            cmds.append("0.106 0.141 0.196 rg")
            cmds.append(f"BT /F2 9 Tf {page_w - margin - 165} {page_h - 72} Td ({cont}) Tj ET")
            return float(page_h - 96)

        box_h = 74.0
        box_bottom = page_h - 92 - box_h
        cmds.append("0.980 0.976 0.965 rg")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re f")
        cmds.append("0.820 0.788 0.725 RG 0.7 w")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re S")

        mid_x = margin + content_w * 0.50
        cmds.append(f"{mid_x:.1f} {box_bottom + 8:.1f} m {mid_x:.1f} {box_bottom + box_h - 8:.1f} l S")

        ly = page_h - 108
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly} Td (TERM WORKLOAD AGGREGATE) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly} Td (FACULTY CAPACITY & BALANCE) Tj ET")

        cmds.append("0.106 0.141 0.196 rg")
        l1 = f"Academic Term: {term_label}   |   Departments: {overview.get('active_department_count', len(groups))}   |   Semesters: {overview.get('configured_branch_semesters', 0)}"
        l2 = f"Total Students: {overview.get('total_students', 0)}   |   Total Divisions: {overview.get('total_divisions', 0)}"
        l3 = f"Workload: {_fmt_num(overview.get('overall_theory_hours', 0))} Th + {_fmt_num(overview.get('overall_lab_hours', 0))} Lab = {_fmt_num(overview.get('overall_total_hours', 0))} hrs/wk"
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {ly - 15} Td ({_pdf_escape(l1)}) Tj ET")
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {ly - 29} Td ({_pdf_escape(l2)}) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly - 43} Td ({_pdf_escape(l3)}) Tj ET")

        r1 = f"Total Faculty Staff (Faculty Meta): {overview.get('total_faculty_count', 0)}"
        r2 = f"Total Faculty Work Capacity: {_fmt_num(overview.get('total_faculty_capacity_hours', 0))} hrs/wk"
        r3 = f"Net Balance (Capacity - Workload): {_fmt_signed_hours(grand_diff)} hrs/wk ({grand_status})"
        cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {ly - 15} Td ({_pdf_escape(r1)}) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly - 29} Td ({_pdf_escape(r2)}) Tj ET")
        if grand_diff < 0:
            cmds.append("0.706 0.137 0.094 rg")
        elif grand_diff > 0:
            cmds.append("0.086 0.439 0.251 rg")
        cmds.append(f"BT /F2 8.8 Tf {mid_x + 12:.1f} {ly - 43} Td ({_pdf_escape(r3)}) Tj ET")

        return float(box_bottom - 14)

    def draw_table_header(cmds: list[str], y_top: float) -> float:
        hdr_h = 30.0
        cmds.append("0.945 0.929 0.894 rg")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re f")
        cmds.append("0.890 0.118 0.235 RG 1.0 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} m {page_w - margin} {y_top - hdr_h:.1f} l S")
        cmds.append("0.773 0.733 0.663 RG 0.6 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re S")

        cmds.append("0.106 0.141 0.196 rg")
        for l1, l2, x, w, align_r in cols:
            if l2:
                x1 = (x + w - 5 - len(l1) * 4.3) if align_r else (x + 4)
                x2 = (x + w - 5 - len(l2) * 4.3) if align_r else (x + 4)
                cmds.append(f"BT /F2 7.6 Tf {x1:.1f} {y_top - 12:.1f} Td ({_pdf_escape(l1)}) Tj ET")
                cmds.append(f"BT /F2 7.6 Tf {x2:.1f} {y_top - 22:.1f} Td ({_pdf_escape(l2)}) Tj ET")
            else:
                x1 = (x + w - 5 - len(l1) * 4.3) if align_r else (x + 4)
                cmds.append(f"BT /F2 7.8 Tf {x1:.1f} {y_top - 17:.1f} Td ({_pdf_escape(l1)}) Tj ET")
        return y_top - hdr_h

    pages_cmds: list[list[str]] = []
    cur_cmds: list[str] = []
    y_cursor = draw_header(cur_cmds, is_first_page=True)
    y_cursor = draw_table_header(cur_cmds, y_cursor)
    bottom_limit = 96.0

    if not groups:
        y_cursor -= 26.0
        cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
        cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")
        cur_cmds.append("0.333 0.376 0.439 rg")
        cur_cmds.append(f"BT /F1 8.5 Tf {margin + 12} {y_cursor + 9:.1f} Td (No department calculations or faculty capacity records found for {term_label}.) Tj ET")
    else:
        for idx, g in enumerate(groups, start=1):
            name_lines = _wrap_lines(str(g.get("branch_name", "")), 29, max_lines=2)
            sem_lines = _wrap_lines(str(g.get("semester_labels", "")), 13, max_lines=2)
            row_h = 32.0 if max(len(name_lines), len(sem_lines)) > 1 else 23.0

            if y_cursor - row_h < bottom_limit:
                pages_cmds.append(cur_cmds)
                cur_cmds = []
                y_cursor = draw_header(cur_cmds, is_first_page=False)
                y_cursor = draw_table_header(cur_cmds, y_cursor)

            y_cursor -= row_h
            if idx % 2 == 0:
                cur_cmds.append("0.980 0.976 0.965 rg")
                cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {row_h:.1f} re f")

            cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
            cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")

            diff_val = float(g.get("difference_hours", 0))
            diff_str = f"{_fmt_signed_hours(diff_val)} hrs"
            status_str = str(g.get("capacity_status", "Balanced"))

            vals: list[Any] = [
                str(idx),
                _truncate(str(g.get("branch_code", "")), 9),
                name_lines,
                sem_lines,
                f"{g.get('total_students', 0)}/{g.get('total_divisions', 0)}",
                _fmt_num(g.get("overall_theory_hours", 0)),
                _fmt_num(g.get("overall_lab_hours", 0)),
                _fmt_num(g.get("overall_total_hours", 0)),
                f"{_fmt_num(g.get('faculty_capacity_hours', 0))} ({g.get('faculty_count', 0)})",
                diff_str,
                status_str,
            ]

            top_y = y_cursor + row_h - 14.5
            for c_i, (val, (_, _, x, w, align_r)) in enumerate(zip(vals, cols)):
                if isinstance(val, list):
                    cur_cmds.append("0.106 0.141 0.196 rg")
                    for l_i, line_txt in enumerate(val):
                        cur_cmds.append(
                            f"BT /F1 8.1 Tf {x + 4:.1f} {top_y - l_i * 10.5:.1f} Td ({_pdf_escape(line_txt)}) Tj ET"
                        )
                else:
                    txt = str(val)
                    if c_i in (9, 10):
                        if diff_val < 0:
                            cur_cmds.append("0.706 0.137 0.094 rg")
                        elif diff_val > 0:
                            cur_cmds.append("0.086 0.439 0.251 rg")
                        else:
                            cur_cmds.append("0.333 0.376 0.439 rg")
                        font_ref = "/F2"
                    elif c_i == 7:
                        cur_cmds.append("0.890 0.118 0.235 rg")
                        font_ref = "/F2"
                    elif c_i == 1:
                        cur_cmds.append("0.106 0.141 0.196 rg")
                        font_ref = "/F2"
                    else:
                        cur_cmds.append("0.106 0.141 0.196 rg")
                        font_ref = "/F3"
                    tx = (x + w - 5 - len(txt) * 4.7) if align_r else (x + 4)
                    cur_cmds.append(
                        f"BT {font_ref} 8.1 Tf {tx:.1f} {y_cursor + (row_h - 8) / 2:.1f} Td ({_pdf_escape(txt)}) Tj ET"
                    )

    if y_cursor - 44 < 48:
        pages_cmds.append(cur_cmds)
        cur_cmds = []
        y_cursor = draw_header(cur_cmds, is_first_page=False)
        y_cursor = draw_table_header(cur_cmds, y_cursor)

    tot_h = 26.0
    y_cursor -= tot_h
    cur_cmds.append("0.976 0.937 0.941 rg")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re f")
    cur_cmds.append("0.890 0.118 0.235 RG 1.1 w")
    cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {tot_h:.1f} re S")

    tot_vals = [
        "",
        "TOTAL",
        f"{len(groups)} Dept(s)",
        f"{overview.get('configured_branch_semesters', 0)} Sem(s)",
        f"{overview.get('total_students', 0)}/{overview.get('total_divisions', 0)}",
        _fmt_num(overview.get("overall_theory_hours", 0)),
        _fmt_num(overview.get("overall_lab_hours", 0)),
        _fmt_num(overview.get("overall_total_hours", 0)),
        f"{_fmt_num(overview.get('total_faculty_capacity_hours', 0))} ({overview.get('total_faculty_count', 0)})",
        f"{_fmt_signed_hours(grand_diff)} hrs",
        grand_status,
    ]
    for c_i, (val, (_, _, x, w, align_r)) in enumerate(zip(tot_vals, cols)):
        if not val:
            continue
        if c_i in (9, 10):
            if grand_diff < 0:
                cur_cmds.append("0.706 0.137 0.094 rg")
            elif grand_diff > 0:
                cur_cmds.append("0.086 0.439 0.251 rg")
            else:
                cur_cmds.append("0.106 0.141 0.196 rg")
        elif c_i == 7:
            cur_cmds.append("0.890 0.118 0.235 rg")
        else:
            cur_cmds.append("0.106 0.141 0.196 rg")
        tx = (x + w - 5 - len(val) * 4.8) if align_r else (x + 4)
        cur_cmds.append(f"BT /F2 8.2 Tf {tx:.1f} {y_cursor + 9:.1f} Td ({_pdf_escape(val)}) Tj ET")

    pages_cmds.append(cur_cmds)
    total_pages = len(pages_cmds)
    page_streams: list[str] = []
    for p_idx, cmds in enumerate(pages_cmds, start=1):
        cmds.append("0.820 0.788 0.725 RG 0.5 w")
        cmds.append(f"{margin} 38 m {page_w - margin} 38 l S")
        cmds.append("0.333 0.376 0.439 rg")
        footer = (
            f"Parul University (FET) - Parul's Hayagriva   |   "
            f"Difference = Faculty Work Capacity - Grand Workload (+ Surplus / - Shortage)   |   "
            f"Page {p_idx} of {total_pages}"
        )
        cmds.append(f"BT /F1 8 Tf {margin} 24 Td ({_pdf_escape(footer)}) Tj ET")
        page_streams.append("\n".join(cmds))

    return _assemble_pdf(page_streams, page_w, page_h)


def export_department_overview_xlsx(
    group: dict[str, Any],
    term_label: str,
    faculty_members: list[dict[str, Any]],
) -> bytes:
    """Export one department's grouped term workload vs. Faculty Meta capacity as .xlsx."""
    b_code = str(group.get("branch_code") or "FET")
    b_name = str(group.get("branch_name") or "Department")
    semesters = group.get("semesters") or []
    diff = float(group.get("difference_hours", 0))
    status = str(group.get("capacity_status") or "Balanced")
    rows_xml: list[str] = []

    def add_row(r_idx: int, cells: list[tuple[Any, int]], height: float | None = None) -> None:
        ht = f' ht="{height}" customHeight="1"' if height else ""
        cell_xml = "".join(_xlsx_cell(r_idx, c_idx, val, st) for c_idx, (val, st) in enumerate(cells, start=1))
        rows_xml.append(f'<row r="{r_idx}"{ht}>{cell_xml}</row>')

    add_row(1, [(f"Parul's Hayagriva — {b_code} ({term_label}) Workload vs. Faculty Capacity", 1)], height=26)
    add_row(2, [("Parul University | Faculty of Engineering and Technology (FET)", 2)], height=18)
    add_row(3, [
        ("Department:", 3), (f"{b_code} — {b_name}", 0),
        ("Term:", 3), (term_label, 0),
        ("Semesters:", 3), (group.get("semester_labels", "None"), 0),
        ("Generated:", 3), (datetime.now().strftime("%d-%b-%Y %H:%M"), 0),
    ])
    add_row(4, [
        ("Department Grand Workload:", 3), (float(group.get("overall_total_hours", 0)), 7),
        ("Faculty Work Capacity:", 3), (float(group.get("faculty_capacity_hours", 0)), 7),
        ("Difference (Cap - Load):", 3), (_fmt_signed_hours(diff), 7),
        ("Status:", 3), (status, 0),
    ])
    rows_xml.append('<row r="5"></row>')

    add_row(6, [(f"SECTION 1: {b_code} GROUPED SEMESTER WORKLOAD ({term_label.upper()})", 3)], height=20)
    sem_headers = [
        "Semester",
        "Timeline",
        "Curriculum Reference",
        "Students",
        "Divisions",
        "Per-Div Hrs",
        "Overall Theory Hrs",
        "Overall Lab Hrs",
        "Overall Total Hrs",
    ]
    add_row(7, [(h, 4) for h in sem_headers], height=24)

    r_cur = 8
    for s in semesters:
        add_row(
            r_cur,
            [
                (f"Sem {s.get('semester_number', '')}", 5),
                (s.get("timeline_label", ""), 5),
                (s.get("curriculum_title") or "—", 5),
                (int(s.get("total_students", 0)), 6),
                (int(s.get("total_divisions", 0)), 6),
                (float(s.get("per_div_total_hours", 0)), 6),
                (float(s.get("overall_theory_hours", 0)), 6),
                (float(s.get("overall_lab_hours", 0)), 6),
                (float(s.get("overall_total_hours", 0)), 6),
            ],
        )
        r_cur += 1

    add_row(
        r_cur,
        [
            ("DEPARTMENT SUBTOTAL", 7),
            (f"{len(semesters)} Sem(s)", 7),
            ("", 7),
            (int(group.get("total_students", 0)), 7),
            (int(group.get("total_divisions", 0)), 7),
            ("-", 7),
            (float(group.get("overall_theory_hours", 0)), 7),
            (float(group.get("overall_lab_hours", 0)), 7),
            (float(group.get("overall_total_hours", 0)), 7),
        ],
        height=22,
    )
    r_cur += 2

    add_row(r_cur, [(f"SECTION 2: {b_code} FACULTY META CAPACITY ROSTER", 3)], height=20)
    r_cur += 1
    fac_headers = [
        "S.No",
        "Designation",
        "Faculty Name",
        "MIS ID",
        "Work Capacity (Hrs/Wk)",
        "Remarks",
    ]
    add_row(r_cur, [(h, 4) for h in fac_headers], height=24)
    r_cur += 1

    for idx, m in enumerate(faculty_members, start=1):
        add_row(
            r_cur,
            [
                (idx, 6),
                (m.get("designation", ""), 5),
                (m.get("name", ""), 5),
                (m.get("mis_id", ""), 5),
                (float(m.get("workload_hours", 0) or 0), 6),
                (m.get("remarks", "") or "—", 5),
            ],
        )
        r_cur += 1

    add_row(
        r_cur,
        [
            ("", 7),
            ("TOTAL CAPACITY", 7),
            (f"{len(faculty_members)} Faculty Member(s)", 7),
            ("", 7),
            (float(group.get("faculty_capacity_hours", 0)), 7),
            (f"Balance vs Load: {_fmt_signed_hours(diff)} hrs ({status})", 7),
        ],
        height=22,
    )

    cols_xml = (
        '<col min="1" max="1" width="18" customWidth="1"/>'
        '<col min="2" max="2" width="24" customWidth="1"/>'
        '<col min="3" max="3" width="32" customWidth="1"/>'
        '<col min="4" max="9" width="18" customWidth="1"/>'
    )
    return _build_xlsx_workbook(f"{b_code} {term_label}", cols_xml, rows_xml)


def export_department_overview_pdf(
    group: dict[str, Any],
    term_label: str,
    faculty_members: list[dict[str, Any]],
) -> bytes:
    """Export one department's grouped term workload vs. Faculty Meta capacity as Landscape A4 PDF."""
    b_code = str(group.get("branch_code") or "FET")
    b_name = str(group.get("branch_name") or "Department")
    semesters = group.get("semesters") or []
    diff = float(group.get("difference_hours", 0))
    status = str(group.get("capacity_status") or "Balanced")

    page_w, page_h = 842, 595  # Landscape A4
    margin = 34
    content_w = page_w - 2 * margin  # 774 pt
    generated_at = datetime.now().strftime("%d-%b-%Y %H:%M")

    # Semester table columns summing to 774 pt
    sem_specs = [
        ("Sem", 44, True),
        ("Timeline", 142, False),
        ("Curriculum Reference", 184, False),
        ("Students", 62, True),
        ("Divisions", 58, True),
        ("Per-Div Hrs", 68, True),
        ("Theory Hrs", 70, True),
        ("Lab Hrs", 68, True),
        ("Overall Total", 78, True),
    ]
    sem_cols: list[tuple[str, float, float, bool]] = []
    cx = float(margin)
    for label, w, align_r in sem_specs:
        sem_cols.append((label, cx, float(w), align_r))
        cx += w

    # Faculty table columns summing to 774 pt
    fac_specs = [
        ("S.No", 36, True),
        ("Designation", 140, False),
        ("Faculty Name", 190, False),
        ("MIS ID", 96, False),
        ("Work Capacity", 102, True),
        ("Remarks", 210, False),
    ]
    fac_cols: list[tuple[str, float, float, bool]] = []
    cx = float(margin)
    for label, w, align_r in fac_specs:
        fac_cols.append((label, cx, float(w), align_r))
        cx += w

    def draw_header(cmds: list[str], is_first_page: bool) -> float:
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 32} {content_w} 6 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 35} {content_w} 2 re f")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"{margin} {page_h - 82} 42 42 re f")
        cmds.append("1.000 0.824 0.000 rg")
        cmds.append(f"{margin} {page_h - 70} 42 12 re f")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F2 11 Tf {margin + 10} {page_h - 54} Td (Parul) Tj ET")
        cmds.append("0.133 0.133 0.133 rg")
        cmds.append(f"BT /F2 6.2 Tf {margin + 4} {page_h - 66} Td (NAAC A++) Tj ET")
        cmds.append("1 1 1 rg")
        cmds.append(f"BT /F1 5.5 Tf {margin + 12} {page_h - 78} Td (FET) Tj ET")

        uni_title = _pdf_escape("PARUL UNIVERSITY  -  FACULTY OF ENGINEERING AND TECHNOLOGY")
        app_sub = _pdf_escape(f"Parul's Hayagriva  |  {b_code} ({term_label}) Workload vs. Faculty Capacity")
        tag_sub = _pdf_escape("Calculations for Great Academic Experience")

        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F5 12.5 Tf {margin + 52} {page_h - 54} Td ({uni_title}) Tj ET")
        cmds.append("0.106 0.141 0.196 rg")
        cmds.append(f"BT /F2 10.5 Tf {margin + 52} {page_h - 69} Td ({app_sub}) Tj ET")
        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8.5 Tf {margin + 52} {page_h - 81} Td ({tag_sub}) Tj ET")

        cmds.append("0.333 0.376 0.439 rg")
        cmds.append(f"BT /F1 8 Tf {page_w - margin - 135} {page_h - 54} Td ({_pdf_escape('Generated: ' + generated_at)}) Tj ET")

        if not is_first_page:
            cont = _pdf_escape(f"{b_code} - {term_label} Overview (Continued)")
            cmds.append("0.106 0.141 0.196 rg")
            cmds.append(f"BT /F2 9 Tf {page_w - margin - 175} {page_h - 72} Td ({cont}) Tj ET")
            return float(page_h - 96)

        box_h = 74.0
        box_bottom = page_h - 92 - box_h
        cmds.append("0.980 0.976 0.965 rg")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re f")
        cmds.append("0.820 0.788 0.725 RG 0.7 w")
        cmds.append(f"{margin} {box_bottom:.1f} {content_w} {box_h:.1f} re S")

        mid_x = margin + content_w * 0.50
        cmds.append(f"{mid_x:.1f} {box_bottom + 8:.1f} m {mid_x:.1f} {box_bottom + box_h - 8:.1f} l S")

        ly = page_h - 108
        cmds.append("0.890 0.118 0.235 rg")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly} Td (DEPARTMENT WORKLOAD SUMMARY) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly} Td (FACULTY CAPACITY & BALANCE) Tj ET")

        cmds.append("0.106 0.141 0.196 rg")
        l1 = f"Department: {b_code} - {_truncate(b_name, 38)}"
        l2 = f"Term: {term_label}   |   Semesters: {group.get('semester_labels', 'None')}   |   Students/Divs: {group.get('total_students', 0)} / {group.get('total_divisions', 0)}"
        l3 = f"Grand Workload: {_fmt_num(group.get('overall_theory_hours', 0))} Th + {_fmt_num(group.get('overall_lab_hours', 0))} Lab = {_fmt_num(group.get('overall_total_hours', 0))} hrs/wk"
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {ly - 15} Td ({_pdf_escape(l1)}) Tj ET")
        cmds.append(f"BT /F1 8.5 Tf {margin + 12} {ly - 29} Td ({_pdf_escape(l2)}) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {margin + 12} {ly - 43} Td ({_pdf_escape(l3)}) Tj ET")

        r1 = f"Faculty Staff Count (Faculty Meta): {group.get('faculty_count', len(faculty_members))}"
        r2 = f"Department Faculty Work Capacity: {_fmt_num(group.get('faculty_capacity_hours', 0))} hrs/wk"
        r3 = f"Difference (Capacity - Workload): {_fmt_signed_hours(diff)} hrs/wk ({status})"
        cmds.append(f"BT /F1 8.5 Tf {mid_x + 12:.1f} {ly - 15} Td ({_pdf_escape(r1)}) Tj ET")
        cmds.append(f"BT /F2 8.5 Tf {mid_x + 12:.1f} {ly - 29} Td ({_pdf_escape(r2)}) Tj ET")
        if diff < 0:
            cmds.append("0.706 0.137 0.094 rg")
        elif diff > 0:
            cmds.append("0.086 0.439 0.251 rg")
        cmds.append(f"BT /F2 8.8 Tf {mid_x + 12:.1f} {ly - 43} Td ({_pdf_escape(r3)}) Tj ET")

        return float(box_bottom - 16)

    def draw_generic_header(cmds: list[str], y_top: float, cols_def: list[tuple[str, float, float, bool]]) -> float:
        hdr_h = 25.0
        cmds.append("0.945 0.929 0.894 rg")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re f")
        cmds.append("0.890 0.118 0.235 RG 1.0 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} m {page_w - margin} {y_top - hdr_h:.1f} l S")
        cmds.append("0.773 0.733 0.663 RG 0.6 w")
        cmds.append(f"{margin} {y_top - hdr_h:.1f} {content_w} {hdr_h} re S")
        cmds.append("0.106 0.141 0.196 rg")
        for label, x, w, align_r in cols_def:
            tx = (x + w - 5 - len(label) * 4.5) if align_r else (x + 5)
            cmds.append(f"BT /F2 8.0 Tf {tx:.1f} {y_top - 16:.1f} Td ({_pdf_escape(label)}) Tj ET")
        return y_top - hdr_h

    pages_cmds: list[list[str]] = []
    cur_cmds: list[str] = []
    y_cursor = draw_header(cur_cmds, is_first_page=True)
    bottom_limit = 72.0

    # Section 1: Grouped Semesters
    cur_cmds.append("0.890 0.118 0.235 rg")
    cur_cmds.append(f"BT /F2 9.0 Tf {margin} {y_cursor:.1f} Td ({_pdf_escape('SECTION 1: GROUPED SEMESTER WORKLOAD (' + term_label.upper() + ')')}) Tj ET")
    y_cursor -= 8.0
    y_cursor = draw_generic_header(cur_cmds, y_cursor, sem_cols)

    if not semesters:
        y_cursor -= 24.0
        cur_cmds.append("0.333 0.376 0.439 rg")
        cur_cmds.append(f"BT /F1 8.5 Tf {margin + 8} {y_cursor + 8:.1f} Td ({_pdf_escape('No saved ' + term_label + ' semesters for ' + b_code + '.')}) Tj ET")
    else:
        for idx, s in enumerate(semesters, start=1):
            row_h = 22.0
            if y_cursor - row_h < bottom_limit:
                pages_cmds.append(cur_cmds)
                cur_cmds = []
                y_cursor = draw_header(cur_cmds, is_first_page=False)
                y_cursor = draw_generic_header(cur_cmds, y_cursor, sem_cols)
            y_cursor -= row_h
            if idx % 2 == 0:
                cur_cmds.append("0.980 0.976 0.965 rg")
                cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {row_h:.1f} re f")
            cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
            cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")

            vals = [
                f"Sem {s.get('semester_number', '')}",
                _truncate(str(s.get("timeline_label", "")), 26),
                _truncate(str(s.get("curriculum_title") or "—"), 34),
                str(s.get("total_students", 0)),
                str(s.get("total_divisions", 0)),
                _fmt_num(s.get("per_div_total_hours", 0)),
                _fmt_num(s.get("overall_theory_hours", 0)),
                _fmt_num(s.get("overall_lab_hours", 0)),
                _fmt_num(s.get("overall_total_hours", 0)),
            ]
            for c_i, (val, (_, x, w, align_r)) in enumerate(zip(vals, sem_cols)):
                cur_cmds.append("0.890 0.118 0.235 rg" if c_i == 8 else "0.106 0.141 0.196 rg")
                font_ref = "/F2" if c_i in (0, 8) else ("/F3" if align_r else "/F1")
                tx = (x + w - 5 - len(val) * 4.7) if align_r else (x + 5)
                cur_cmds.append(f"BT {font_ref} 8.1 Tf {tx:.1f} {y_cursor + 7:.1f} Td ({_pdf_escape(val)}) Tj ET")

        # Department subtotal row
        y_cursor -= 24.0
        cur_cmds.append("0.976 0.937 0.941 rg")
        cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} 24.0 re f")
        cur_cmds.append("0.890 0.118 0.235 RG 1.0 w")
        cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} 24.0 re S")
        sub_vals = [
            "TOTAL",
            f"{len(semesters)} Sem(s)",
            "",
            str(group.get("total_students", 0)),
            str(group.get("total_divisions", 0)),
            "-",
            _fmt_num(group.get("overall_theory_hours", 0)),
            _fmt_num(group.get("overall_lab_hours", 0)),
            _fmt_num(group.get("overall_total_hours", 0)),
        ]
        for c_i, (val, (_, x, w, align_r)) in enumerate(zip(sub_vals, sem_cols)):
            if not val:
                continue
            cur_cmds.append("0.890 0.118 0.235 rg" if c_i == 8 else "0.106 0.141 0.196 rg")
            tx = (x + w - 5 - len(val) * 4.8) if align_r else (x + 5)
            cur_cmds.append(f"BT /F2 8.2 Tf {tx:.1f} {y_cursor + 8:.1f} Td ({_pdf_escape(val)}) Tj ET")

    # Section 2: Faculty Meta Roster
    y_cursor -= 24.0
    if y_cursor - 60 < bottom_limit:
        pages_cmds.append(cur_cmds)
        cur_cmds = []
        y_cursor = draw_header(cur_cmds, is_first_page=False)

    cur_cmds.append("0.890 0.118 0.235 rg")
    cur_cmds.append(f"BT /F2 9.0 Tf {margin} {y_cursor:.1f} Td ({_pdf_escape('SECTION 2: ' + b_code + ' FACULTY META CAPACITY ROSTER')}) Tj ET")
    y_cursor -= 8.0
    y_cursor = draw_generic_header(cur_cmds, y_cursor, fac_cols)

    if not faculty_members:
        y_cursor -= 24.0
        cur_cmds.append("0.333 0.376 0.439 rg")
        cur_cmds.append(f"BT /F1 8.5 Tf {margin + 8} {y_cursor + 8:.1f} Td ({_pdf_escape('No faculty members recorded in Faculty Meta for ' + b_code + '.')}) Tj ET")
    else:
        for idx, m in enumerate(faculty_members, start=1):
            row_h = 22.0
            if y_cursor - row_h < bottom_limit:
                pages_cmds.append(cur_cmds)
                cur_cmds = []
                y_cursor = draw_header(cur_cmds, is_first_page=False)
                y_cursor = draw_generic_header(cur_cmds, y_cursor, fac_cols)
            y_cursor -= row_h
            if idx % 2 == 0:
                cur_cmds.append("0.980 0.976 0.965 rg")
                cur_cmds.append(f"{margin} {y_cursor:.1f} {content_w} {row_h:.1f} re f")
            cur_cmds.append("0.867 0.839 0.788 RG 0.5 w")
            cur_cmds.append(f"{margin} {y_cursor:.1f} m {page_w - margin} {y_cursor:.1f} l S")

            f_vals = [
                str(idx),
                _truncate(str(m.get("designation", "")), 24),
                _truncate(str(m.get("name", "")), 34),
                _truncate(str(m.get("mis_id", "")), 16),
                f"{_fmt_num(m.get('workload_hours', 0))} hrs",
                _truncate(str(m.get("remarks", "") or "—"), 38),
            ]
            for c_i, (val, (_, x, w, align_r)) in enumerate(zip(f_vals, fac_cols)):
                cur_cmds.append("0.890 0.118 0.235 rg" if c_i == 4 else "0.106 0.141 0.196 rg")
                font_ref = "/F2" if c_i in (1, 4) else ("/F3" if c_i in (0, 3) else "/F1")
                tx = (x + w - 5 - len(val) * 4.7) if align_r else (x + 5)
                cur_cmds.append(f"BT {font_ref} 8.1 Tf {tx:.1f} {y_cursor + 7:.1f} Td ({_pdf_escape(val)}) Tj ET")

    pages_cmds.append(cur_cmds)
    total_pages = len(pages_cmds)
    page_streams: list[str] = []
    for p_idx, cmds in enumerate(pages_cmds, start=1):
        cmds.append("0.820 0.788 0.725 RG 0.5 w")
        cmds.append(f"{margin} 38 m {page_w - margin} 38 l S")
        cmds.append("0.333 0.376 0.439 rg")
        footer = (
            f"Parul University (FET) - Parul's Hayagriva   |   "
            f"{b_code} ({term_label}) Workload vs. Capacity: {_fmt_signed_hours(diff)} hrs ({status})   |   "
            f"Page {p_idx} of {total_pages}"
        )
        cmds.append(f"BT /F1 8 Tf {margin} 24 Td ({_pdf_escape(footer)}) Tj ET")
        page_streams.append("\n".join(cmds))

    return _assemble_pdf(page_streams, page_w, page_h)
