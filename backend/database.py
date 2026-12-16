"""SQLite persistence layer for Parul's Hayagriva."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .calculator import calculate_semester_workload

DEFAULT_FET_BRANCHES: list[tuple[str, str, str, int, str, str]] = [
    ("CSE", "Computer Science & Engineering", "Core computing, algorithms, systems, and software engineering", 8, "Computing & AI", "B.Tech"),
    ("CSE-AI", "CSE (Artificial Intelligence)", "Intelligent systems, reasoning, NLP, and applied AI engineering", 8, "Computing & AI", "B.Tech"),
    ("CSE-AIML", "CSE (Artificial Intelligence & ML)", "Machine learning, deep neural architectures, and AI engineering", 8, "Computing & AI", "B.Tech"),
    ("AI-DS", "Artificial Intelligence & Data Science", "Statistical modeling, data engineering, and predictive analytics", 8, "Computing & AI", "B.Tech"),
    ("CSE-BDA", "CSE (Big Data Analytics)", "Distributed data pipelines, Hadoop/Spark ecosystems, and analytics", 8, "Computing & AI", "B.Tech"),
    ("CSE-CC", "CSE (Cloud Computing)", "Cloud-native architecture, DevOps, virtualization, and distributed systems", 8, "Computing & AI", "B.Tech"),
    ("CSE-CS", "CSE (Cyber Security)", "Network defense, cryptography, ethical hacking, and digital forensics", 8, "Computing & AI", "B.Tech"),
    ("CSE-QAI", "CSE (Quantum Computing in AI)", "Quantum algorithms, QML, and next-generation computing systems", 8, "Computing & AI", "B.Tech"),
    ("IT", "Information Technology", "Enterprise software, cloud infrastructure, and information systems", 8, "Computing & AI", "B.Tech"),
    ("ECE", "Electronics & Communication Engg.", "VLSI design, embedded systems, signal processing, and communications", 8, "Electrical & Electronics", "B.Tech"),
    ("EE", "Electrical Engineering", "Power systems, electrical machines, EV drives, and control automation", 8, "Electrical & Electronics", "B.Tech"),
    ("ME", "Mechanical Engineering", "Thermodynamics, manufacturing, CAD/CAM, and mechanical design", 8, "Core & Mechanical", "B.Tech"),
    ("AUTO", "Automobile Engineering", "Vehicle dynamics, powertrain systems, IC engines, and EV mobility", 8, "Core & Mechanical", "B.Tech"),
    ("MTR", "Mechatronics Engineering", "Integrated mechanical, electronic, and autonomous control systems", 8, "Core & Mechanical", "B.Tech"),
    ("ROB-AI", "Robotics & Artificial Intelligence", "Autonomous robotics, kinematics, computer vision, and control", 8, "Core & Mechanical", "B.Tech"),
    ("AE", "Aeronautical / Aerospace Engg.", "Aerodynamics, propulsion, flight mechanics, and avionics", 8, "Core & Mechanical", "B.Tech"),
    ("CE", "Civil Engineering", "Structural engineering, geotechnics, and sustainable infrastructure", 8, "Infrastructure & BioTech", "B.Tech"),
    ("CHE", "Chemical Engineering", "Process engineering, reaction kinetics, and chemical plant design", 8, "Infrastructure & BioTech", "B.Tech"),
    ("PET", "Petroleum Engineering", "Reservoir engineering, drilling technology, and petrochemical systems", 8, "Infrastructure & BioTech", "B.Tech"),
    ("BME", "Biomedical Engineering", "Medical instrumentation, biomechanics, and healthcare diagnostics", 8, "Infrastructure & BioTech", "B.Tech"),
    ("BT", "Biotechnology", "Bioprocess engineering, molecular biology, and bioinformatics", 8, "Infrastructure & BioTech", "B.Tech"),
    ("AG", "Agricultural Engineering", "Farm machinery, irrigation engineering, and precision agriculture", 8, "Infrastructure & BioTech", "B.Tech"),
    ("FT", "Food & Dairy Technology", "Food processing, quality assurance, preservation, and dairy systems", 8, "Infrastructure & BioTech", "B.Tech"),
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class HayagrivaDatabase:
    """Manages SQLite storage for FET branches, curriculum references, and workload timelines."""

    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)
        self.uploads_dir = self.data_dir / "uploads"
        self.db_path = self.data_dir / "hayagriva.db"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_branches()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS branches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    faculty TEXT NOT NULL DEFAULT 'FACULTY OF ENGINEERING AND TECHNOLOGY',
                    description TEXT NOT NULL DEFAULT '',
                    total_semesters INTEGER NOT NULL DEFAULT 8,
                    category TEXT NOT NULL DEFAULT 'Computing & AI',
                    programme_level TEXT NOT NULL DEFAULT 'B.Tech',
                    is_default INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS curriculum_refs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    authority TEXT NOT NULL,
                    effective_date TEXT NOT NULL,
                    academic_year TEXT NOT NULL,
                    branch_code TEXT NOT NULL DEFAULT 'ALL',
                    semester_number INTEGER NOT NULL DEFAULT 0,
                    notes TEXT NOT NULL DEFAULT '',
                    file_name TEXT NOT NULL DEFAULT '',
                    stored_filename TEXT NOT NULL DEFAULT '',
                    file_size INTEGER NOT NULL DEFAULT 0,
                    mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
                    sha256 TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workload_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    branch_id INTEGER NOT NULL,
                    semester_number INTEGER NOT NULL,
                    timeline_label TEXT NOT NULL,
                    effective_date TEXT NOT NULL,
                    revision_note TEXT NOT NULL DEFAULT '',
                    curriculum_ref_id INTEGER NULL,
                    total_students INTEGER NOT NULL,
                    division_capacity INTEGER NOT NULL,
                    total_divisions INTEGER NOT NULL,
                    per_div_theory_hours REAL NOT NULL,
                    per_div_lab_hours REAL NOT NULL,
                    per_div_total_hours REAL NOT NULL,
                    overall_theory_hours REAL NOT NULL,
                    overall_lab_hours REAL NOT NULL,
                    overall_total_hours REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE CASCADE,
                    FOREIGN KEY (curriculum_ref_id) REFERENCES curriculum_refs(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS snapshot_subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_id INTEGER NOT NULL,
                    sno INTEGER NOT NULL,
                    subject_code TEXT NOT NULL DEFAULT '',
                    subject_name TEXT NOT NULL,
                    theory_credits REAL NOT NULL,
                    lab_credits REAL NOT NULL,
                    lab_batches INTEGER NOT NULL,
                    theory_hours_per_div REAL NOT NULL,
                    lab_hours_per_div REAL NOT NULL,
                    total_hours_per_div REAL NOT NULL,
                    overall_theory_hours REAL NOT NULL,
                    overall_lab_hours REAL NOT NULL,
                    overall_total_hours REAL NOT NULL,
                    FOREIGN KEY (snapshot_id) REFERENCES workload_snapshots(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_snapshots_branch_sem
                    ON workload_snapshots(branch_id, semester_number, effective_date DESC, id DESC);
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(branches)").fetchall()}
            if "category" not in cols:
                conn.execute("ALTER TABLE branches ADD COLUMN category TEXT NOT NULL DEFAULT 'Computing & AI'")
            if "programme_level" not in cols:
                conn.execute("ALTER TABLE branches ADD COLUMN programme_level TEXT NOT NULL DEFAULT 'B.Tech'")

    def _seed_branches(self) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            for code, name, desc, sems, category, level in DEFAULT_FET_BRANCHES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO branches
                        (code, name, faculty, description, total_semesters, category, programme_level, is_default, created_at)
                    VALUES (?, ?, 'FACULTY OF ENGINEERING AND TECHNOLOGY', ?, ?, ?, ?, 1, ?)
                    """,
                    (code, name, desc, sems, category, level, now),
                )
                conn.execute(
                    """
                    UPDATE branches
                    SET category = ?, programme_level = ?
                    WHERE code = ? AND is_default = 1
                    """,
                    (category, level, code),
                )

    def list_branches(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT b.*,
                       (SELECT COUNT(DISTINCT ws.semester_number)
                        FROM workload_snapshots ws WHERE ws.branch_id = b.id) AS configured_semesters,
                       (SELECT COUNT(*)
                        FROM workload_snapshots ws WHERE ws.branch_id = b.id) AS snapshot_count
                FROM branches b
                ORDER BY b.is_default DESC, b.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_branch(self, branch_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
            return dict(row) if row else None

    def create_branch(
        self,
        code: str,
        name: str,
        description: str = "",
        total_semesters: int = 8,
        category: str = "Computing & AI",
        programme_level: str = "B.Tech",
    ) -> dict[str, Any]:
        clean_code = code.strip().upper()
        clean_name = name.strip()
        if not clean_code or not clean_name:
            raise ValueError("Branch code and name are required.")
        sems = max(1, min(12, int(total_semesters)))
        clean_cat = category.strip() or "Other Engineering"
        clean_lvl = programme_level.strip() or "B.Tech"
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO branches (code, name, faculty, description, total_semesters, category, programme_level, is_default, created_at)
                VALUES (?, ?, 'FACULTY OF ENGINEERING AND TECHNOLOGY', ?, ?, ?, ?, 0, ?)
                """,
                (clean_code, clean_name, description.strip(), sems, clean_cat, clean_lvl, now),
            )
            row = conn.execute("SELECT * FROM branches WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def delete_branch(self, branch_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT is_default FROM branches WHERE id = ?", (branch_id,)).fetchone()
            if not row:
                return False
            if row["is_default"]:
                raise ValueError("Built-in FET branches cannot be deleted.")
            conn.execute("DELETE FROM branches WHERE id = ?", (branch_id,))
            return True

    def save_curriculum_ref(
        self,
        title: str,
        authority: str,
        effective_date: str,
        academic_year: str,
        branch_code: str = "ALL",
        semester_number: int = 0,
        notes: str = "",
        file_name: str = "",
        file_bytes: bytes | None = None,
        mime_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        clean_title = title.strip()
        clean_auth = authority.strip() or "Government / Statutory Body"
        if not clean_title:
            raise ValueError("Curriculum reference title is required.")

        stored_filename = ""
        file_size = 0
        sha256_hex = ""
        safe_name = os.path.basename(file_name.strip()) if file_name else ""

        if file_bytes is not None and len(file_bytes) > 0:
            sha256_hex = hashlib.sha256(file_bytes).hexdigest()
            file_size = len(file_bytes)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            ext = Path(safe_name).suffix if safe_name else ".bin"
            stored_filename = f"{stamp}_{sha256_hex[:12]}{ext}"
            target_path = self.uploads_dir / stored_filename
            target_path.write_bytes(file_bytes)

        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO curriculum_refs (
                    title, authority, effective_date, academic_year,
                    branch_code, semester_number, notes, file_name,
                    stored_filename, file_size, mime_type, sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_title,
                    clean_auth,
                    effective_date.strip() or datetime.now().strftime("%Y-%m-%d"),
                    academic_year.strip() or "2026-27",
                    (branch_code.strip().upper() or "ALL"),
                    int(semester_number or 0),
                    notes.strip(),
                    safe_name,
                    stored_filename,
                    file_size,
                    mime_type or "application/octet-stream",
                    sha256_hex,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM curriculum_refs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_curriculum_refs(
        self, branch_code: str | None = None, semester_number: int | None = None
    ) -> list[dict[str, Any]]:
        query = """
            SELECT c.*,
                   (SELECT COUNT(*) FROM workload_snapshots ws WHERE ws.curriculum_ref_id = c.id) AS linked_snapshots
            FROM curriculum_refs c
            WHERE 1=1
        """
        params: list[Any] = []
        if branch_code and branch_code.upper() != "ALL":
            query += " AND (c.branch_code = 'ALL' OR c.branch_code = ?)"
            params.append(branch_code.upper())
        if semester_number is not None and semester_number > 0:
            query += " AND (c.semester_number = 0 OR c.semester_number = ?)"
            params.append(int(semester_number))
        query += " ORDER BY c.effective_date DESC, c.id DESC"

        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_curriculum_ref(self, ref_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM curriculum_refs WHERE id = ?", (ref_id,)
            ).fetchone()
            return dict(row) if row else None

    def delete_curriculum_ref(self, ref_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT stored_filename FROM curriculum_refs WHERE id = ?", (ref_id,)
            ).fetchone()
            if not row:
                return False
            stored = row["stored_filename"]
            conn.execute("DELETE FROM curriculum_refs WHERE id = ?", (ref_id,))
        if stored:
            file_path = self.uploads_dir / stored
            if file_path.exists():
                file_path.unlink()
        return True

    def save_snapshot(
        self,
        branch_id: int,
        semester_number: int,
        total_students: int,
        division_capacity: int,
        subjects: list[dict[str, Any]],
        timeline_label: str = "",
        effective_date: str = "",
        revision_note: str = "",
        curriculum_ref_id: int | None = None,
    ) -> dict[str, Any]:
        branch = self.get_branch(branch_id)
        if not branch:
            raise ValueError(f"Branch id {branch_id} not found.")
        sem = int(semester_number)
        if sem < 1 or sem > branch["total_semesters"]:
            raise ValueError(f"Semester must be between 1 and {branch['total_semesters']}.")

        computed = calculate_semester_workload(total_students, division_capacity, subjects)
        div_info = computed["division_info"]
        totals = computed["totals"]

        clean_label = timeline_label.strip() or f"AY {datetime.now().year}-{str(datetime.now().year + 1)[-2:]}"
        clean_date = effective_date.strip() or datetime.now().strftime("%Y-%m-%d")
        now = utc_now_iso()

        with self.connect() as conn:
            if curriculum_ref_id is not None:
                ref_row = conn.execute(
                    "SELECT id FROM curriculum_refs WHERE id = ?", (curriculum_ref_id,)
                ).fetchone()
                if not ref_row:
                    curriculum_ref_id = None

            cur = conn.execute(
                """
                INSERT INTO workload_snapshots (
                    branch_id, semester_number, timeline_label, effective_date,
                    revision_note, curriculum_ref_id, total_students, division_capacity,
                    total_divisions, per_div_theory_hours, per_div_lab_hours,
                    per_div_total_hours, overall_theory_hours, overall_lab_hours,
                    overall_total_hours, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    branch_id,
                    sem,
                    clean_label,
                    clean_date,
                    revision_note.strip(),
                    curriculum_ref_id,
                    div_info["total_students"],
                    div_info["division_capacity"],
                    div_info["total_divisions"],
                    totals["per_div_theory_hours"],
                    totals["per_div_lab_hours"],
                    totals["per_div_total_hours"],
                    totals["overall_theory_hours"],
                    totals["overall_lab_hours"],
                    totals["overall_total_hours"],
                    now,
                ),
            )
            snapshot_id = cur.lastrowid

            for subj in computed["subjects"]:
                conn.execute(
                    """
                    INSERT INTO snapshot_subjects (
                        snapshot_id, sno, subject_code, subject_name,
                        theory_credits, lab_credits, lab_batches,
                        theory_hours_per_div, lab_hours_per_div, total_hours_per_div,
                        overall_theory_hours, overall_lab_hours, overall_total_hours
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        subj["sno"],
                        subj["subject_code"],
                        subj["subject_name"],
                        subj["theory_credits"],
                        subj["lab_credits"],
                        subj["lab_batches"],
                        subj["theory_hours_per_div"],
                        subj["lab_hours_per_div"],
                        subj["total_hours_per_div"],
                        subj["overall_theory_hours"],
                        subj["overall_lab_hours"],
                        subj["overall_total_hours"],
                    ),
                )

        loaded = self.get_snapshot(snapshot_id)
        assert loaded is not None
        return loaded

    def get_snapshot(self, snapshot_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT ws.*,
                       b.code AS branch_code,
                       b.name AS branch_name,
                       b.faculty AS faculty_name,
                       c.title AS curriculum_title,
                       c.authority AS curriculum_authority,
                       c.academic_year AS curriculum_academic_year,
                       c.file_name AS curriculum_file_name
                FROM workload_snapshots ws
                JOIN branches b ON b.id = ws.branch_id
                LEFT JOIN curriculum_refs c ON c.id = ws.curriculum_ref_id
                WHERE ws.id = ?
                """,
                (snapshot_id,),
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            subj_rows = conn.execute(
                "SELECT * FROM snapshot_subjects WHERE snapshot_id = ? ORDER BY sno ASC, id ASC",
                (snapshot_id,),
            ).fetchall()
            data["subjects"] = [dict(s) for s in subj_rows]
            return data

    def list_timeline(
        self,
        branch_id: int | None = None,
        semester_number: int | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT ws.*,
                   b.code AS branch_code,
                   b.name AS branch_name,
                   c.title AS curriculum_title,
                   c.authority AS curriculum_authority,
                   (SELECT COUNT(*) FROM snapshot_subjects ss WHERE ss.snapshot_id = ws.id) AS subject_count
            FROM workload_snapshots ws
            JOIN branches b ON b.id = ws.branch_id
            LEFT JOIN curriculum_refs c ON c.id = ws.curriculum_ref_id
            WHERE 1=1
        """
        params: list[Any] = []
        if branch_id is not None:
            query += " AND ws.branch_id = ?"
            params.append(int(branch_id))
        if semester_number is not None and semester_number > 0:
            query += " AND ws.semester_number = ?"
            params.append(int(semester_number))
        query += " ORDER BY ws.effective_date DESC, ws.id DESC"

        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_latest_snapshot(
        self, branch_id: int, semester_number: int
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM workload_snapshots
                WHERE branch_id = ? AND semester_number = ?
                ORDER BY effective_date DESC, id DESC
                LIMIT 1
                """,
                (branch_id, semester_number),
            ).fetchone()
            if not row:
                return None
        return self.get_snapshot(row["id"])

    def delete_snapshot(self, snapshot_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM workload_snapshots WHERE id = ?", (snapshot_id,)
            )
            return cur.rowcount > 0

    def get_fet_overview(self) -> dict[str, Any]:
        """Aggregate the latest workload calculation across all FET branches and semesters."""
        with self.connect() as conn:
            branches = self.list_branches()
            latest_rows = conn.execute(
                """
                SELECT ws.*,
                       b.code AS branch_code,
                       b.name AS branch_name,
                       c.title AS curriculum_title
                FROM workload_snapshots ws
                JOIN branches b ON b.id = ws.branch_id
                LEFT JOIN curriculum_refs c ON c.id = ws.curriculum_ref_id
                WHERE ws.id IN (
                    SELECT ws2.id
                    FROM workload_snapshots ws2
                    WHERE ws2.branch_id = ws.branch_id
                      AND ws2.semester_number = ws.semester_number
                    ORDER BY ws2.effective_date DESC, ws2.id DESC
                    LIMIT 1
                )
                ORDER BY b.id ASC, ws.semester_number ASC
                """
            ).fetchall()
            latest_list = [dict(r) for r in latest_rows]

        total_students = sum(r["total_students"] for r in latest_list)
        total_divisions = sum(r["total_divisions"] for r in latest_list)
        total_overall_theory = round(sum(r["overall_theory_hours"] for r in latest_list), 2)
        total_overall_lab = round(sum(r["overall_lab_hours"] for r in latest_list), 2)
        total_overall_hours = round(sum(r["overall_total_hours"] for r in latest_list), 2)

        return {
            "faculty": "FACULTY OF ENGINEERING AND TECHNOLOGY",
            "branch_count": len(branches),
            "configured_branch_semesters": len(latest_list),
            "total_students": total_students,
            "total_divisions": total_divisions,
            "overall_theory_hours": total_overall_theory,
            "overall_lab_hours": total_overall_lab,
            "overall_total_hours": total_overall_hours,
            "latest_semesters": latest_list,
        }
