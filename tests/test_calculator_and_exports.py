"""Unit tests for Parul's Hayagriva workload engine, persistence, and exporters."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from backend.calculator import calculate_divisions, calculate_semester_workload, parse_subjects_csv
from backend.database import HayagrivaDatabase
from backend.exporters import export_csv, export_pdf, export_xlsx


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

        div_rem = calculate_divisions(185, 60)
        self.assertEqual(div_rem["total_divisions"], 4)
        self.assertEqual(div_rem["remainder_students"], 5)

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


if __name__ == "__main__":
    unittest.main()
