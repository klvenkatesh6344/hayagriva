"""Deterministic weekly teaching-hours workload calculator for Parul's Hayagriva."""

from __future__ import annotations

import csv
import io
import math
from typing import Any


def _clean_num(value: Any, default: float = 0.0, allow_float: bool = True) -> float | int:
    """Parse a non-negative numeric input safely."""
    if value is None or value == "":
        return 0 if not allow_float else default
    num = float(value)
    if math.isnan(num) or math.isinf(num) or num < 0:
        raise ValueError(f"Numeric value must be non-negative, got: {value!r}")
    if not allow_float:
        return int(round(num))
    return int(num) if num.is_integer() else round(num, 2)


def get_semester_term(semester_number: int) -> str:
    """Return 'Odd Term' for odd semesters (1,3,5,7...) and 'Even Term' for even semesters (2,4,6,8...)."""
    return "Odd Term" if int(semester_number) % 2 == 1 else "Even Term"


def calculate_divisions(
    total_students: int,
    division_capacity: int,
    min_new_division_students: int | None = None,
) -> dict[str, Any]:
    """Divide enrolled students into divisions with smart packing for small remainders.

    If remaining students after filling full divisions are fewer than
    `min_new_division_students` (defaults to 50% of division capacity), pack them
    evenly into the existing divisions instead of opening a tiny extra division.
    """
    students = int(_clean_num(total_students, 0, allow_float=False))
    capacity = int(_clean_num(division_capacity, 1, allow_float=False))
    if capacity <= 0:
        raise ValueError("Division capacity must be greater than 0.")

    auto_threshold = math.ceil(capacity * 0.5)
    threshold = (
        int(_clean_num(min_new_division_students, auto_threshold, allow_float=False))
        if min_new_division_students not in (None, "", 0)
        else auto_threshold
    )
    threshold = max(1, min(capacity, threshold))

    if students == 0:
        return {
            "total_students": 0,
            "division_capacity": capacity,
            "min_new_division_students": threshold,
            "total_divisions": 0,
            "full_divisions": 0,
            "remainder_students": 0,
            "packed_remainder": False,
            "distribution_summary": "0 students enrolled",
        }

    if students <= capacity:
        return {
            "total_students": students,
            "division_capacity": capacity,
            "min_new_division_students": threshold,
            "total_divisions": 1,
            "full_divisions": 1 if students == capacity else 0,
            "remainder_students": 0 if students == capacity else students,
            "packed_remainder": False,
            "distribution_summary": f"1 division × {students} students",
        }

    base_divs = students // capacity
    remainder = students % capacity
    packed_remainder = False

    if remainder == 0:
        total_divisions = base_divs
    elif remainder < threshold:
        total_divisions = base_divs
        packed_remainder = True
    else:
        total_divisions = base_divs + 1

    avg_floor = students // total_divisions
    extra_count = students % total_divisions
    if extra_count == 0:
        summary = f"{total_divisions} divisions × {avg_floor} students"
    else:
        low_count = total_divisions - extra_count
        summary = (
            f"{total_divisions} divisions "
            f"({extra_count} × {avg_floor + 1} + {low_count} × {avg_floor} students)"
        )
    if packed_remainder:
        summary += f" • packed {remainder} remainder"

    return {
        "total_students": students,
        "division_capacity": capacity,
        "min_new_division_students": threshold,
        "total_divisions": total_divisions,
        "full_divisions": base_divs,
        "remainder_students": remainder,
        "packed_remainder": packed_remainder,
        "distribution_summary": summary,
    }


def calculate_subject_workload(
    subject: dict[str, Any],
    total_divisions: int,
    sno: int = 1,
) -> dict[str, Any]:
    """Compute per-division and all-division weekly teaching hours for one subject.

    Rules:
    - Each Theory Credit = 1 Theory Teaching Hour / week (per division)
    - Each Lab Credit = 2 Lab Teaching Hours / week / batch (per division)
    - Individual Total (per division) = Theory Teaching Hours + Lab Teaching Hours
    - Overall Hours = Per-division hours × Total Divisions
    """
    name = str(subject.get("subject_name") or subject.get("name") or "").strip()
    if not name:
        raise ValueError(f"Row {sno}: Subject name is required.")

    code = str(subject.get("subject_code") or subject.get("code") or "").strip()
    theory_credits = _clean_num(subject.get("theory_credits", 0), 0.0, allow_float=True)
    lab_credits = _clean_num(subject.get("lab_credits", 0), 0.0, allow_float=True)
    lab_batches = int(_clean_num(subject.get("lab_batches", 0), 0, allow_float=False))

    theory_hours_per_div = _clean_num(theory_credits * 1, 0.0, allow_float=True)
    lab_hours_per_div = _clean_num(lab_credits * 2 * lab_batches, 0.0, allow_float=True)
    total_hours_per_div = _clean_num(
        theory_hours_per_div + lab_hours_per_div, 0.0, allow_float=True
    )

    divisions = max(0, int(total_divisions))
    overall_theory_hours = _clean_num(
        theory_hours_per_div * divisions, 0.0, allow_float=True
    )
    overall_lab_hours = _clean_num(
        lab_hours_per_div * divisions, 0.0, allow_float=True
    )
    overall_total_hours = _clean_num(
        total_hours_per_div * divisions, 0.0, allow_float=True
    )

    return {
        "sno": sno,
        "subject_code": code,
        "subject_name": name,
        "theory_credits": theory_credits,
        "lab_credits": lab_credits,
        "lab_batches": lab_batches,
        "theory_hours_per_div": theory_hours_per_div,
        "lab_hours_per_div": lab_hours_per_div,
        "total_hours_per_div": total_hours_per_div,
        "overall_theory_hours": overall_theory_hours,
        "overall_lab_hours": overall_lab_hours,
        "overall_total_hours": overall_total_hours,
    }


def calculate_semester_workload(
    total_students: int,
    division_capacity: int,
    subjects: list[dict[str, Any]],
    min_new_division_students: int | None = None,
) -> dict[str, Any]:
    """Compute complete weekly workload metrics for a branch semester."""
    division_info = calculate_divisions(
        total_students,
        division_capacity,
        min_new_division_students=min_new_division_students,
    )
    total_divisions = division_info["total_divisions"]

    computed_subjects: list[dict[str, Any]] = []
    for idx, raw_subject in enumerate(subjects, start=1):
        computed_subjects.append(
            calculate_subject_workload(raw_subject, total_divisions, sno=idx)
        )

    def _sum(field: str) -> float | int:
        total = sum(float(item[field]) for item in computed_subjects)
        return int(total) if total.is_integer() else round(total, 2)

    totals = {
        "subject_count": len(computed_subjects),
        "total_theory_credits": _sum("theory_credits"),
        "total_lab_credits": _sum("lab_credits"),
        "per_div_theory_hours": _sum("theory_hours_per_div"),
        "per_div_lab_hours": _sum("lab_hours_per_div"),
        "per_div_total_hours": _sum("total_hours_per_div"),
        "overall_theory_hours": _sum("overall_theory_hours"),
        "overall_lab_hours": _sum("overall_lab_hours"),
        "overall_total_hours": _sum("overall_total_hours"),
    }

    return {
        "division_info": division_info,
        "subjects": computed_subjects,
        "totals": totals,
    }


def parse_subjects_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse subject rows from an uploaded curriculum/workload CSV string."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV appears to be empty or missing a header row.")

    normalized_rows: list[dict[str, Any]] = []
    for row in reader:
        lowered = {
            (k or "").strip().lower(): (v or "").strip()
            for k, v in row.items()
            if k is not None
        }
        name = (
            lowered.get("subjects")
            or lowered.get("subject")
            or lowered.get("subject name")
            or lowered.get("subject_name")
            or ""
        )
        if not name:
            continue
        code = lowered.get("subject code") or lowered.get("subject_code") or lowered.get("code") or ""
        theory = lowered.get("theory credits") or lowered.get("theory_credits") or lowered.get("theory") or "0"
        lab = lowered.get("lab credits") or lowered.get("lab_credits") or lowered.get("lab") or "0"
        batches = lowered.get("lab batches") or lowered.get("lab_batches") or lowered.get("batches") or "2"

        normalized_rows.append(
            {
                "subject_code": code,
                "subject_name": name,
                "theory_credits": float(theory),
                "lab_credits": float(lab),
                "lab_batches": int(float(batches)),
            }
        )

    if not normalized_rows:
        raise ValueError("No valid subject rows found in CSV.")
    return normalized_rows


_DESIGNATION_ALIASES: dict[str, str] = {
    "professor": "Professor",
    "prof": "Professor",
    "prof.": "Professor",
    "associate professor": "Associate Professor",
    "assoc professor": "Associate Professor",
    "assoc. professor": "Associate Professor",
    "assoc prof": "Associate Professor",
    "assoc. prof": "Associate Professor",
    "assoc. prof.": "Associate Professor",
    "assistant professor": "Assistant Professor",
    "asst professor": "Assistant Professor",
    "asst. professor": "Assistant Professor",
    "asst prof": "Assistant Professor",
    "asst. prof": "Assistant Professor",
    "asst. prof.": "Assistant Professor",
    "technical trainer": "Technical Trainer",
    "tech trainer": "Technical Trainer",
    "trainer": "Technical Trainer",
    "lab trainer": "Technical Trainer",
    "lect": "Lecturer",
    "lecturer": "Lecturer",
    "lect.": "Lecturer",
    
}


def normalize_faculty_designation(raw: str) -> str:
    """Normalize designation text or common abbreviations to an official designation."""
    cleaned = " ".join(str(raw or "").strip().lower().split())
    if cleaned in _DESIGNATION_ALIASES:
        return _DESIGNATION_ALIASES[cleaned]
    raise ValueError(
        f"Unrecognized designation {raw!r}. Expected Professor, Associate Professor, "
        "Assistant Professor, or Technical Trainer, or Lecturer."
    )


def parse_faculty_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse faculty member rows from an uploaded CSV string for a department."""
    cleaned_text = csv_text.lstrip("\ufeff").strip()
    if not cleaned_text:
        raise ValueError("CSV file is empty.")
    reader = csv.DictReader(io.StringIO(cleaned_text))
    if not reader.fieldnames:
        raise ValueError("CSV appears to be missing a header row.")

    parsed_rows: list[dict[str, Any]] = []
    for row_idx, row in enumerate(reader, start=2):
        lowered = {
            (k or "").strip().lstrip("\ufeff").lower(): (v or "").strip()
            for k, v in row.items()
            if k is not None
        }
        if not any(lowered.values()):
            continue

        raw_desig = (
            lowered.get("designation")
            or lowered.get("role")
            or lowered.get("post")
            or lowered.get("cadre")
            or lowered.get("position")
            or ""
        )
        name = (
            lowered.get("name")
            or lowered.get("faculty name")
            or lowered.get("faculty_name")
            or lowered.get("full name")
            or lowered.get("full_name")
            or ""
        )
        mis_id = (
            lowered.get("mis id")
            or lowered.get("mis_id")
            or lowered.get("mis")
            or lowered.get("emp id")
            or lowered.get("emp_id")
            or lowered.get("employee id")
            or lowered.get("staff id")
            or lowered.get("id")
            or ""
        )
        raw_hours = (
            lowered.get("workload hours")
            or lowered.get("workload_hours")
            or lowered.get("no. of hours workload")
            or lowered.get("no of hours workload")
            or lowered.get("workload")
            or lowered.get("hours/week")
            or lowered.get("hours")
            or lowered.get("hrs")
            or "0"
        )
        remarks = (
            lowered.get("remarks")
            or lowered.get("remark")
            or lowered.get("notes")
            or lowered.get("note")
            or lowered.get("comments")
            or ""
        )

        if not name or not mis_id:
            raise ValueError(f"CSV row {row_idx}: Faculty Name and MIS ID are required.")
        try:
            designation = normalize_faculty_designation(raw_desig)
        except ValueError as exc:
            raise ValueError(f"CSV row {row_idx}: {exc}") from exc

        try:
            hours = _clean_num(raw_hours, 0.0, allow_float=True)
        except ValueError as exc:
            raise ValueError(f"CSV row {row_idx}: Invalid workload hours ({exc}).") from exc

        parsed_rows.append(
            {
                "designation": designation,
                "name": name,
                "mis_id": mis_id.upper(),
                "workload_hours": float(hours),
                "remarks": remarks,
            }
        )

    if not parsed_rows:
        raise ValueError("No valid faculty rows found in CSV.")
    return parsed_rows
