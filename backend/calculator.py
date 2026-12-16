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


def calculate_divisions(total_students: int, division_capacity: int) -> dict[str, Any]:
    """Divide enrolled students into divisions of given capacity."""
    students = int(_clean_num(total_students, 0, allow_float=False))
    capacity = int(_clean_num(division_capacity, 1, allow_float=False))
    if capacity <= 0:
        raise ValueError("Division capacity must be greater than 0.")

    if students == 0:
        return {
            "total_students": 0,
            "division_capacity": capacity,
            "total_divisions": 0,
            "full_divisions": 0,
            "remainder_students": 0,
            "distribution_summary": "0 students enrolled",
        }

    total_divisions = math.ceil(students / capacity)
    full_divisions = students // capacity
    remainder = students % capacity

    if remainder == 0:
        summary = f"{total_divisions} divisions × {capacity} students"
    else:
        summary = (
            f"{total_divisions} divisions "
            f"({full_divisions} × {capacity} + 1 × {remainder} students)"
        )

    return {
        "total_students": students,
        "division_capacity": capacity,
        "total_divisions": total_divisions,
        "full_divisions": full_divisions,
        "remainder_students": remainder,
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
) -> dict[str, Any]:
    """Compute complete weekly workload metrics for a branch semester."""
    division_info = calculate_divisions(total_students, division_capacity)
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
