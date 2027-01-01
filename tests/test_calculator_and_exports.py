"""Unit tests for Parul's Hayagriva workload engine, persistence, and exporters."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from backend.calculator import (
    calculate_divisions,
    calculate_semester_workload,
    get_semester_term,
    parse_faculty_csv,
    parse_subjects_csv,
)
from backend.database import DuplicateCalculationError, HayagrivaDatabase
from backend.exporters import (
    export_csv,
    export_department_overview_pdf,
    export_department_overview_xlsx,
    export_faculty_pdf,
    export_faculty_xlsx,
    export_overview_pdf,
    export_overview_xlsx,
    export_pdf,
    export_xlsx,
)


SAMPLE_CSV = """SNO,Subjects,Theory Credits,Lab Credits,Lab Batches,Theory Teaching Hours,Lab Teaching Hours,Total Teaching Hours
1,Data Structure Algorithms,4,2,2,4,8,8
2,Operating System,3,1,2,3,4,7
3,Data Base Management System,3,1,2,3,4,7
4,Mathematics,3,0,2,3,0,3
5,Professional Skills,2,0,2,2,0,2
"""


class HayagrivaTests(unittest.TestCase):
    def test_division_calculation(self) -> None:
        div = calculate_divisions(3000, 75)
        self.assertEqual(div["total_divisions"], 40)
        self.assertEqual(div["remainder_students"], 0)
        self.assertFalse(div["packed_remainder"])

        # 3025 with capacity 75 -> 25 remainder (< 38 auto threshold), packed into 40 divisions
        div_packed = calculate_divisions(3025, 75)
        self.assertEqual(div_packed["total_divisions"], 40)
        self.assertTrue(div_packed["packed_remainder"])
        self.assertIn("25 × 76 + 15 × 75", div_packed["distribution_summary"])

        # 3045 with capacity 75 -> 45 remainder (>= 38), opens 41st division
        div_extra = calculate_divisions(3045, 75)
        self.assertEqual(div_extra["total_divisions"], 41)
        self.assertFalse(div_extra["packed_remainder"])

    def test_semester_terms(self) -> None:
        self.assertEqual(get_semester_term(1), "Odd Term")
        self.assertEqual(get_semester_term(3), "Odd Term")
        self.assertEqual(get_semester_term(2), "Even Term")
        self.assertEqual(get_semester_term(8), "Even Term")

    def test_semester_workload_matches_rules_and_example(self) -> None:
        subjects = parse_subjects_csv(SAMPLE_CSV)
        self.assertEqual(len(subjects), 5)

        result = calculate_semester_workload(
            total_students=3000,
            division_capacity=75,
            subjects=subjects,
        )
        self.assertEqual(result["division_info"]["total_divisions"], 40)

        # Row 1: DSA (4 theory + 2*2*2 = 8 lab = 12 per division -> 480 across 40 divisions)
        dsa = result["subjects"][0]
        self.assertEqual(dsa["theory_hours_per_div"], 4)
        self.assertEqual(dsa["lab_hours_per_div"], 8)
        self.assertEqual(dsa["total_hours_per_div"], 12)
        self.assertEqual(dsa["overall_theory_hours"], 160)
        self.assertEqual(dsa["overall_lab_hours"], 320)
        self.assertEqual(dsa["overall_total_hours"], 480)

        totals = result["totals"]
        self.assertEqual(totals["per_div_theory_hours"], 15)
        self.assertEqual(totals["per_div_lab_hours"], 16)
        self.assertEqual(totals["per_div_total_hours"], 31)
        self.assertEqual(totals["overall_theory_hours"], 600)
        self.assertEqual(totals["overall_lab_hours"], 640)
        self.assertEqual(totals["overall_total_hours"], 1240)

    def test_database_timeline_and_curriculum_ref(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = HayagrivaDatabase(Path(tmp))
            branches = db.list_branches()
            self.assertGreaterEqual(len(branches), 10)
            cse = branches[0]

            ref = db.save_curriculum_ref(
                title="AICTE Model Curriculum 2026",
                authority="AICTE",
                effective_date="2026-07-01",
                academic_year="2026-27",
                branch_code=cse["code"],
                semester_number=3,
                file_name="aicte_2026.txt",
                file_bytes=b"AICTE curriculum reference",
                mime_type="text/plain",
            )
            self.assertEqual(ref["file_name"], "aicte_2026.txt")

            snap = db.save_snapshot(
                branch_id=cse["id"],
                semester_number=3,
                total_students=3000,
                division_capacity=75,
                subjects=parse_subjects_csv(SAMPLE_CSV),
                timeline_label="AY 2026-27 Odd",
                effective_date="2026-07-15",
                curriculum_ref_id=ref["id"],
            )
            self.assertEqual(snap["total_divisions"], 40)
            self.assertEqual(snap["overall_total_hours"], 1240)
            self.assertEqual(snap["curriculum_title"], "AICTE Model Curriculum 2026")

            xlsx_bytes = export_xlsx(snap)
            with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zf:
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())

            pdf_bytes = export_pdf(snap)
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"PARUL UNIVERSITY", pdf_bytes)
            self.assertIn(b"AICTE Model Curriculum 2026", pdf_bytes)
            self.assertIn(b"GRAND OVERALL WORKLOAD = 1240 hrs/wk", pdf_bytes)
            self.assertIn(b"%%EOF", pdf_bytes)

            csv_bytes = export_csv(snap)
            self.assertIn(b"Data Structure Algorithms", csv_bytes)

            # Duplicate save for same (branch, semester, academic year) must be blocked
            with self.assertRaises(DuplicateCalculationError):
                db.save_snapshot(
                    branch_id=cse["id"],
                    semester_number=3,
                    total_students=2400,
                    division_capacity=75,
                    subjects=parse_subjects_csv(SAMPLE_CSV),
                    timeline_label="2026-27 • Odd Term",
                    effective_date="2026-08-01",
                )

            # Different academic year for same branch & semester is allowed
            next_ay = db.save_snapshot(
                branch_id=cse["id"],
                semester_number=3,
                total_students=3000,
                division_capacity=75,
                subjects=parse_subjects_csv(SAMPLE_CSV),
                timeline_label="AY 2027-28 Odd",
                effective_date="2027-07-15",
            )
            self.assertEqual(next_ay["academic_year"], "2027-28")

            # Updating existing snapshot in place works without creating a duplicate
            updated_snap = db.update_snapshot(
                snapshot_id=snap["id"],
                branch_id=cse["id"],
                semester_number=3,
                total_students=1500,
                division_capacity=75,
                subjects=parse_subjects_csv(SAMPLE_CSV),
                timeline_label="AY 2026-27 Odd",
                effective_date="2026-07-20",
                revision_note="Adjusted intake",
            )
            assert updated_snap is not None
            self.assertEqual(updated_snap["id"], snap["id"])
            self.assertEqual(updated_snap["total_divisions"], 20)
            self.assertEqual(updated_snap["overall_total_hours"], 620)
            self.assertEqual(len(db.list_timeline(cse["id"], 3)), 2)

            # Updating a snapshot into another snapshot's (branch, semester, academic_year) is blocked
            with self.assertRaises(DuplicateCalculationError):
                db.update_snapshot(
                    snapshot_id=next_ay["id"],
                    branch_id=cse["id"],
                    semester_number=3,
                    total_students=1500,
                    division_capacity=75,
                    subjects=parse_subjects_csv(SAMPLE_CSV),
                    timeline_label="AY 2026-27 Odd",
                    effective_date="2026-07-20",
                )

            # Restore snap back to 3000 students for Odd/Even overview assertions below
            db.update_snapshot(
                snapshot_id=snap["id"],
                branch_id=cse["id"],
                semester_number=3,
                total_students=3000,
                division_capacity=75,
                subjects=parse_subjects_csv(SAMPLE_CSV),
                timeline_label="AY 2026-27 Odd",
                effective_date="2026-07-15",
            )

            # Save an Even Term semester too and verify Odd vs Even FET Overview filtering
            db.save_snapshot(
                branch_id=cse["id"],
                semester_number=4,
                total_students=1500,
                division_capacity=75,
                subjects=parse_subjects_csv(SAMPLE_CSV),
                timeline_label="AY 2026-27 Even",
                effective_date="2026-12-01",
            )
            odd_ov = db.get_fet_overview("Odd Term")
            even_ov = db.get_fet_overview("Even Term")
            self.assertEqual(odd_ov["configured_branch_semesters"], 1)
            self.assertEqual(odd_ov["overall_total_hours"], 1240)
            self.assertEqual(even_ov["configured_branch_semesters"], 1)
            self.assertEqual(even_ov["overall_total_hours"], 620)

    def test_faculty_meta_crud(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = HayagrivaDatabase(Path(tmp))
            cse = db.list_branches()[0]
            created = db.create_faculty(
                branch_id=cse["id"],
                designation="Professor",
                name="Dr. A. Mehta",
                mis_id="PUFET001",
                workload_hours=14,
                remarks="DSA Lead",
            )
            self.assertEqual(created["designation"], "Professor")
            self.assertEqual(len(db.list_faculty(cse["id"])), 1)

            updated = db.update_faculty(
                faculty_id=created["id"],
                designation="Associate Professor",
                name="Dr. A. Mehta",
                mis_id="PUFET001",
                workload_hours=18,
                remarks="Updated load",
            )
            self.assertIsNotNone(updated)
            self.assertEqual(updated["workload_hours"], 18)

            fac_xlsx = export_faculty_xlsx(cse, db.list_faculty(cse["id"]))
            with zipfile.ZipFile(BytesIO(fac_xlsx), "r") as zf:
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())
                sheet_txt = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
                self.assertIn("PUFET001", sheet_txt)
                self.assertIn("Dr. A. Mehta", sheet_txt)

            fac_pdf = export_faculty_pdf(cse, db.list_faculty(cse["id"]))
            self.assertTrue(fac_pdf.startswith(b"%PDF-1.4"))
            self.assertIn(b"PUFET001", fac_pdf)
            self.assertIn(b"Dr. A. Mehta", fac_pdf)
            self.assertIn(b"18 hrs", fac_pdf)
            self.assertIn(b"%%EOF", fac_pdf)

            self.assertTrue(db.delete_faculty(created["id"]))
            self.assertEqual(len(db.list_faculty(cse["id"])), 0)

    def test_faculty_csv_import(self) -> None:
        csv_data = (
            "\ufeffDesignation,Name,MIS ID,Workload Hours,Remarks\n"
            "Prof.,Dr. K. Shah,pufet101,12,HOD\n"
            "Assoc. Prof.,Dr. N. Desai,pufet102,16,OS Coordinator\n"
            "Asst. Prof.,Prof. R. Verma,pufet103,18,DSA Lab\n"
            "Trainer,Mr. S. Joshi,pufet104,22,Python & Cloud Lab\n"
            "Lect.,Mr. V. Rao,pufet105,20,Tutorial\n"
        )
        parsed = parse_faculty_csv(csv_data)
        self.assertEqual(len(parsed), 5)
        self.assertEqual(parsed[0]["designation"], "Professor")
        self.assertEqual(parsed[1]["designation"], "Associate Professor")
        self.assertEqual(parsed[2]["designation"], "Assistant Professor")
        self.assertEqual(parsed[3]["designation"], "Technical Trainer")
        self.assertEqual(parsed[4]["designation"], "Lecturer")
        self.assertEqual(parsed[0]["mis_id"], "PUFET101")

        with tempfile.TemporaryDirectory() as tmp:
            db = HayagrivaDatabase(Path(tmp))
            cse = db.list_branches()[0]
            created_list = db.bulk_create_faculty(cse["id"], parsed)
            self.assertEqual(len(created_list), 5)
            self.assertEqual(len(db.list_faculty(cse["id"])), 5)

    def test_stale_lab_hours_auto_repair(self) -> None:
        """Reproduces 951 students / 14 divs / 13 theory + 2 lab credits (2 batches): 238 -> 294."""
        with tempfile.TemporaryDirectory() as tmp:
            db = HayagrivaDatabase(Path(tmp))
            cse_ds = next(b for b in db.list_branches() if b["code"] == "CSE-DS")
            subjects = [
                {"subject_name": "Core Theory", "theory_credits": 13, "lab_credits": 2, "lab_batches": 2}
            ]
            snap = db.save_snapshot(
                branch_id=cse_ds["id"],
                semester_number=7,
                total_students=951,
                division_capacity=70,
                subjects=subjects,
                timeline_label="AY 2026-27 • Odd Term",
            )
            self.assertEqual(snap["total_divisions"], 14)
            self.assertEqual(snap["overall_theory_hours"], 182)
            self.assertEqual(snap["overall_lab_hours"], 112)
            self.assertEqual(snap["overall_total_hours"], 294)

            # Simulate legacy row saved without the 2x lab multiplier (lab=56, total=238)
            with db.connect() as conn:
                conn.execute(
                    "UPDATE snapshot_subjects SET lab_hours_per_div = 4, total_hours_per_div = 17, overall_lab_hours = 56, overall_total_hours = 238 WHERE snapshot_id = ?",
                    (snap["id"],),
                )
                conn.execute(
                    "UPDATE workload_snapshots SET per_div_lab_hours = 4, per_div_total_hours = 17, overall_lab_hours = 56, overall_total_hours = 238 WHERE id = ?",
                    (snap["id"],),
                )

            reopened = HayagrivaDatabase(Path(tmp))
            repaired = reopened.get_snapshot(snap["id"])
            assert repaired is not None
            self.assertEqual(repaired["per_div_total_hours"], 21)
            self.assertEqual(repaired["overall_lab_hours"], 112)
            self.assertEqual(repaired["overall_total_hours"], 294)

    def test_overview_department_grouping_capacity_comparison_and_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = HayagrivaDatabase(Path(tmp))
            branches = {b["code"]: b for b in db.list_branches()}
            cse = branches["CSE"]
            it = branches["IT"]

            # Save Sem 3 and Sem 5 for CSE (both Odd Term -> grouped together under CSE)
            db.save_snapshot(
                branch_id=cse["id"],
                semester_number=3,
                total_students=300,
                division_capacity=75,  # 4 divs
                subjects=[{"subject_name": "DSA", "theory_credits": 4, "lab_credits": 1, "lab_batches": 2}],  # 4 + 4 = 8/div -> 32 hrs
                timeline_label="AY 2026-27 • Odd Term",
            )
            db.save_snapshot(
                branch_id=cse["id"],
                semester_number=5,
                total_students=150,
                division_capacity=75,  # 2 divs
                subjects=[{"subject_name": "CN", "theory_credits": 3, "lab_credits": 1, "lab_batches": 2}],  # 3 + 4 = 7/div -> 14 hrs
                timeline_label="AY 2026-27 • Odd Term",
            )
            # Save Sem 1 for IT (Odd Term)
            db.save_snapshot(
                branch_id=it["id"],
                semester_number=1,
                total_students=150,
                division_capacity=75,  # 2 divs
                subjects=[{"subject_name": "Math", "theory_credits": 4, "lab_credits": 0, "lab_batches": 0}],  # 4/div -> 8 hrs
                timeline_label="AY 2026-27 • Odd Term",
            )

            # Faculty Meta: CSE capacity = 40 hrs (Shortage: 40 - 46 = -6), IT capacity = 20 hrs (Surplus: 20 - 8 = +12)
            db.create_faculty(cse["id"], "Professor", "Dr. One", "MIS101", 20, "")
            db.create_faculty(cse["id"], "Assistant Professor", "Prof. Two", "MIS102", 20, "")
            db.create_faculty(it["id"], "Assistant Professor", "Prof. Three", "MIS201", 20, "")

            ov = db.get_fet_overview("Odd Term")
            self.assertEqual(ov["active_department_count"], 2)
            self.assertEqual(ov["configured_branch_semesters"], 3)
            self.assertEqual(ov["overall_total_hours"], 54)
            self.assertEqual(ov["total_faculty_capacity_hours"], 60)
            self.assertEqual(ov["grand_difference_hours"], 6)

            groups_by_code = {g["branch_code"]: g for g in ov["department_groups"]}
            cse_grp = groups_by_code["CSE"]
            self.assertEqual(cse_grp["semester_labels"], "Sem 3, 5")
            self.assertEqual(cse_grp["overall_total_hours"], 46)
            self.assertEqual(cse_grp["faculty_capacity_hours"], 40)
            self.assertEqual(cse_grp["difference_hours"], -6)
            self.assertEqual(cse_grp["capacity_status"], "Shortage")

            it_grp = groups_by_code["IT"]
            self.assertEqual(it_grp["semester_labels"], "Sem 1")
            self.assertEqual(it_grp["overall_total_hours"], 8)
            self.assertEqual(it_grp["faculty_capacity_hours"], 20)
            self.assertEqual(it_grp["difference_hours"], 12)
            self.assertEqual(it_grp["capacity_status"], "Surplus")

            ov_xlsx = export_overview_xlsx(ov)
            with zipfile.ZipFile(BytesIO(ov_xlsx), "r") as zf:
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())
                xml_txt = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
                self.assertIn("Sem 3, 5", xml_txt)
                self.assertIn("Shortage", xml_txt)
                self.assertIn("Surplus", xml_txt)

            ov_pdf = export_overview_pdf(ov)
            self.assertTrue(ov_pdf.startswith(b"%PDF-1.4"))
            self.assertIn(b"Sem 3, 5", ov_pdf)
            self.assertIn(b"-6 hrs", ov_pdf)
            self.assertIn(b"+12 hrs", ov_pdf)
            self.assertIn(b"%%EOF", ov_pdf)

            cse_faculty = db.list_faculty(cse["id"])
            dept_xlsx = export_department_overview_xlsx(cse_grp, "Odd Term", cse_faculty)
            with zipfile.ZipFile(BytesIO(dept_xlsx), "r") as zf:
                self.assertIn("xl/worksheets/sheet1.xml", zf.namelist())
                dept_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
                self.assertIn("CSE", dept_xml)
                self.assertIn("MIS101", dept_xml)
                self.assertIn("-6", dept_xml)

            dept_pdf = export_department_overview_pdf(cse_grp, "Odd Term", cse_faculty)
            self.assertTrue(dept_pdf.startswith(b"%PDF-1.4"))
            self.assertIn(b"CSE (Odd Term) Workload vs. Faculty Capacity", dept_pdf)
            self.assertIn(b"MIS101", dept_pdf)
            self.assertIn(b"-6 hrs/wk (Shortage)", dept_pdf)
            self.assertIn(b"%%EOF", dept_pdf)


if __name__ == "__main__":
    unittest.main()
