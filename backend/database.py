"""SQLite persistence layer for Parul's Hayagriva."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .calculator import calculate_semester_workload, get_semester_term

FACULTY_DESIGNATIONS: tuple[str, ...] = (
    "Professor",
    "Associate Professor",
    "Assistant Professor",
    "Technical Trainer",
    "Lecturer",
)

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


def extract_academic_year(timeline_label: str, effective_date: str = "") -> str:
    """Extract normalized academic year (e.g. '2026-27') from timeline label or date."""
    text = str(timeline_label or "").strip()
    m = re.search(r"(20\d{2})\s*[-/]\s*(\d{2,4})", text)
    if m:
        start_yr = int(m.group(1))
        end_raw = m.group(2)
        end_short = end_raw[-2:] if len(end_raw) >= 2 else str((start_yr + 1) % 100).zfill(2)
        return f"{start_yr}-{end_short}"
    m_yr = re.search(r"(20\d{2})", text)
    if m_yr:
        yr = int(m_yr.group(1))
        return f"{yr}-{str(yr + 1)[-2:]}"
    if effective_date and re.match(r"20\d{2}", effective_date.strip()):
        yr = int(effective_date.strip()[:4])
        return f"{yr}-{str(yr + 1)[-2:]}"
    if text:
        return text.lower()
    yr = datetime.now().year
    return f"{yr}-{str(yr + 1)[-2:]}"


class DuplicateCalculationError(ValueError):
    """Raised when saving a calculation for an existing (branch, semester, academic_year)."""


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
                    term_type TEXT NOT NULL DEFAULT 'Odd Term',
                    academic_year TEXT NOT NULL DEFAULT '',
                    timeline_label TEXT NOT NULL,
                    effective_date TEXT NOT NULL,
                    revision_note TEXT NOT NULL DEFAULT '',
                    curriculum_ref_id INTEGER NULL,
                    total_students INTEGER NOT NULL,
                    division_capacity INTEGER NOT NULL,
                    min_new_division_students INTEGER NOT NULL DEFAULT 0,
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

                CREATE TABLE IF NOT EXISTS faculty_members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    branch_id INTEGER NOT NULL,
                    designation TEXT NOT NULL,
                    name TEXT NOT NULL,
                    mis_id TEXT NOT NULL,
                    workload_hours REAL NOT NULL DEFAULT 0,
                    remarks TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE CASCADE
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

                CREATE INDEX IF NOT EXISTS idx_faculty_branch
                    ON faculty_members(branch_id, id DESC);
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(branches)").fetchall()}
            if "category" not in cols:
                conn.execute("ALTER TABLE branches ADD COLUMN category TEXT NOT NULL DEFAULT 'Computing & AI'")
            if "programme_level" not in cols:
                conn.execute("ALTER TABLE branches ADD COLUMN programme_level TEXT NOT NULL DEFAULT 'B.Tech'")

            snap_cols = {r["name"] for r in conn.execute("PRAGMA table_info(workload_snapshots)").fetchall()}
            if "min_new_division_students" not in snap_cols:
                conn.execute("ALTER TABLE workload_snapshots ADD COLUMN min_new_division_students INTEGER NOT NULL DEFAULT 0")
            if "term_type" not in snap_cols:
                conn.execute("ALTER TABLE workload_snapshots ADD COLUMN term_type TEXT NOT NULL DEFAULT 'Odd Term'")
                conn.execute("UPDATE workload_snapshots SET term_type = CASE WHEN semester_number % 2 = 1 THEN 'Odd Term' ELSE 'Even Term' END")
            if "academic_year" not in snap_cols:
                conn.execute("ALTER TABLE workload_snapshots ADD COLUMN academic_year TEXT NOT NULL DEFAULT ''")

            missing_ay = conn.execute(
                "SELECT id, timeline_label, effective_date FROM workload_snapshots WHERE academic_year = ''"
            ).fetchall()
            for r in missing_ay:
                ay = extract_academic_year(r["timeline_label"], r["effective_date"])
                conn.execute("UPDATE workload_snapshots SET academic_year = ? WHERE id = ?", (ay, r["id"]))

            self._repair_stale_lab_hours(conn)

    def _repair_stale_lab_hours(self, conn: sqlite3.Connection) -> None:
        """Repair any historical snapshot_subjects saved without the 2x lab-hours factor."""
        stale = conn.execute(
            """
            SELECT ss.id, ss.snapshot_id, ss.theory_hours_per_div, ss.lab_credits, ss.lab_batches, ws.total_divisions
            FROM snapshot_subjects ss
            JOIN workload_snapshots ws ON ws.id = ss.snapshot_id
            WHERE ss.lab_credits > 0
              AND ss.lab_batches > 0
              AND ABS(ss.lab_hours_per_div - (ss.lab_credits * ss.lab_batches)) < 0.01
            """
        ).fetchall()
        if not stale:
            return
        affected_snaps: set[int] = set()
        for row in stale:
            lab_div = round(float(row["lab_credits"]) * 2.0 * int(row["lab_batches"]), 2)
            tot_div = round(float(row["theory_hours_per_div"]) + lab_div, 2)
            divs = max(0, int(row["total_divisions"]))
            ov_lab = round(lab_div * divs, 2)
            ov_tot = round(tot_div * divs, 2)
            conn.execute(
                """
                UPDATE snapshot_subjects
                SET lab_hours_per_div = ?, total_hours_per_div = ?,
                    overall_lab_hours = ?, overall_total_hours = ?
                WHERE id = ?
                """,
                (lab_div, tot_div, ov_lab, ov_tot, row["id"]),
            )
            affected_snaps.add(int(row["snapshot_id"]))

        for snap_id in affected_snaps:
            sums = conn.execute(
                """
                SELECT COALESCE(SUM(lab_hours_per_div), 0) AS p_lab,
                       COALESCE(SUM(total_hours_per_div), 0) AS p_tot,
                       COALESCE(SUM(overall_lab_hours), 0) AS o_lab,
                       COALESCE(SUM(overall_total_hours), 0) AS o_tot
                FROM snapshot_subjects WHERE snapshot_id = ?
                """,
                (snap_id,),
            ).fetchone()
            conn.execute(
                """
                UPDATE workload_snapshots
                SET per_div_lab_hours = ?, per_div_total_hours = ?,
                    overall_lab_hours = ?, overall_total_hours = ?
                WHERE id = ?
                """,
                (round(sums["p_lab"], 2), round(sums["p_tot"], 2), round(sums["o_lab"], 2), round(sums["o_tot"], 2), snap_id),
            )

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

    def list_faculty(self, branch_id: int | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT f.*,
                   b.code AS branch_code,
                   b.name AS branch_name,
                   b.category AS branch_category
            FROM faculty_members f
            JOIN branches b ON b.id = f.branch_id
            WHERE 1=1
        """
        params: list[Any] = []
        if branch_id is not None:
            query += " AND f.branch_id = ?"
            params.append(int(branch_id))
        query += " ORDER BY b.id ASC, f.id DESC"
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def _validate_faculty_fields(
        self,
        designation: str,
        name: str,
        mis_id: str,
        workload_hours: float,
        remarks: str,
    ) -> tuple[str, str, str, float, str]:
        clean_desig = designation.strip()
        if clean_desig not in FACULTY_DESIGNATIONS:
            raise ValueError(f"Designation must be one of: {', '.join(FACULTY_DESIGNATIONS)}")
        clean_name = name.strip()
        clean_mis = mis_id.strip().upper()
        if not clean_name or not clean_mis:
            raise ValueError("Faculty Name and MIS ID are required.")
        hours = float(workload_hours or 0)
        if hours < 0:
            raise ValueError("Workload hours must be non-negative.")
        return clean_desig, clean_name, clean_mis, round(hours, 2), remarks.strip()

    def create_faculty(
        self,
        branch_id: int,
        designation: str,
        name: str,
        mis_id: str,
        workload_hours: float = 0.0,
        remarks: str = "",
    ) -> dict[str, Any]:
        branch = self.get_branch(branch_id)
        if not branch:
            raise ValueError(f"Department branch id {branch_id} not found.")
        clean_desig, clean_name, clean_mis, hours, clean_remarks = self._validate_faculty_fields(
            designation, name, mis_id, workload_hours, remarks
        )

        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO faculty_members (
                    branch_id, designation, name, mis_id, workload_hours, remarks, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (branch_id, clean_desig, clean_name, clean_mis, hours, clean_remarks, now, now),
            )
            row = conn.execute(
                """
                SELECT f.*, b.code AS branch_code, b.name AS branch_name, b.category AS branch_category
                FROM faculty_members f
                JOIN branches b ON b.id = f.branch_id
                WHERE f.id = ?
                """,
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def bulk_create_faculty(
        self,
        branch_id: int,
        members: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Insert multiple validated faculty records for a department atomically."""
        branch = self.get_branch(branch_id)
        if not branch:
            raise ValueError(f"Department branch id {branch_id} not found.")
        if not members:
            raise ValueError("No faculty rows provided to import.")

        validated = [
            self._validate_faculty_fields(
                str(m.get("designation", "")),
                str(m.get("name", "")),
                str(m.get("mis_id", "")),
                float(m.get("workload_hours", 0) or 0),
                str(m.get("remarks", "")),
            )
            for m in members
        ]
        now = utc_now_iso()
        inserted_ids: list[int] = []
        with self.connect() as conn:
            for clean_desig, clean_name, clean_mis, hours, clean_remarks in validated:
                cur = conn.execute(
                    """
                    INSERT INTO faculty_members (
                        branch_id, designation, name, mis_id, workload_hours, remarks, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (branch_id, clean_desig, clean_name, clean_mis, hours, clean_remarks, now, now),
                )
                inserted_ids.append(int(cur.lastrowid))

            placeholders = ",".join("?" for _ in inserted_ids)
            rows = conn.execute(
                f"""
                SELECT f.*, b.code AS branch_code, b.name AS branch_name, b.category AS branch_category
                FROM faculty_members f
                JOIN branches b ON b.id = f.branch_id
                WHERE f.id IN ({placeholders})
                ORDER BY f.id DESC
                """,
                inserted_ids,
            ).fetchall()
            return [dict(r) for r in rows]

    def update_faculty(
        self,
        faculty_id: int,
        designation: str,
        name: str,
        mis_id: str,
        workload_hours: float = 0.0,
        remarks: str = "",
    ) -> dict[str, Any] | None:
        clean_desig, clean_name, clean_mis, hours, clean_remarks = self._validate_faculty_fields(
            designation, name, mis_id, workload_hours, remarks
        )
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE faculty_members
                SET designation = ?, name = ?, mis_id = ?, workload_hours = ?, remarks = ?, updated_at = ?
                WHERE id = ?
                """,
                (clean_desig, clean_name, clean_mis, hours, clean_remarks, now, faculty_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                """
                SELECT f.*, b.code AS branch_code, b.name AS branch_name, b.category AS branch_category
                FROM faculty_members f
                JOIN branches b ON b.id = f.branch_id
                WHERE f.id = ?
                """,
                (faculty_id,),
            ).fetchone()
            return dict(row)

    def delete_faculty(self, faculty_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM faculty_members WHERE id = ?", (faculty_id,))
            return cur.rowcount > 0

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

    def _prepare_snapshot_payload(
        self,
        conn: sqlite3.Connection,
        branch_id: int,
        semester_number: int,
        total_students: int,
        division_capacity: int,
        subjects: list[dict[str, Any]],
        timeline_label: str,
        effective_date: str,
        curriculum_ref_id: int | None,
        min_new_division_students: int | None,
        exclude_snapshot_id: int | None = None,
    ) -> dict[str, Any]:
        branch = self.get_branch(branch_id)
        if not branch:
            raise ValueError(f"Branch id {branch_id} not found.")
        sem = int(semester_number)
        if sem < 1 or sem > branch["total_semesters"]:
            raise ValueError(f"Semester must be between 1 and {branch['total_semesters']}.")

        computed = calculate_semester_workload(
            total_students,
            division_capacity,
            subjects,
            min_new_division_students=min_new_division_students,
        )
        term_type = get_semester_term(sem)
        clean_label = timeline_label.strip() or f"AY {datetime.now().year}-{str(datetime.now().year + 1)[-2:]} • {term_type}"
        clean_date = effective_date.strip() or datetime.now().strftime("%Y-%m-%d")
        academic_year = extract_academic_year(clean_label, clean_date)

        dup = conn.execute(
            """
            SELECT id, timeline_label FROM workload_snapshots
            WHERE branch_id = ? AND semester_number = ? AND academic_year = ?
              AND (? IS NULL OR id != ?)
            LIMIT 1
            """,
            (branch_id, sem, academic_year, exclude_snapshot_id, exclude_snapshot_id),
        ).fetchone()
        if dup:
            raise DuplicateCalculationError(
                f"A calculation for {branch['code']} Semester {sem} (Academic Year {academic_year}) "
                f"already exists (Snapshot #{dup['id']}). Duplicate calculations for the same "
                "department, semester, and academic year are not allowed."
            )

        valid_ref_id = curriculum_ref_id
        if valid_ref_id is not None:
            ref_row = conn.execute(
                "SELECT id FROM curriculum_refs WHERE id = ?", (valid_ref_id,)
            ).fetchone()
            if not ref_row:
                valid_ref_id = None

        return {
            "sem": sem,
            "term_type": term_type,
            "academic_year": academic_year,
            "clean_label": clean_label,
            "clean_date": clean_date,
            "curriculum_ref_id": valid_ref_id,
            "computed": computed,
        }

    def _insert_snapshot_subjects(
        self, conn: sqlite3.Connection, snapshot_id: int, subjects: list[dict[str, Any]]
    ) -> None:
        for subj in subjects:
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
        min_new_division_students: int | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            prep = self._prepare_snapshot_payload(
                conn,
                branch_id=branch_id,
                semester_number=semester_number,
                total_students=total_students,
                division_capacity=division_capacity,
                subjects=subjects,
                timeline_label=timeline_label,
                effective_date=effective_date,
                curriculum_ref_id=curriculum_ref_id,
                min_new_division_students=min_new_division_students,
                exclude_snapshot_id=None,
            )
            div_info = prep["computed"]["division_info"]
            totals = prep["computed"]["totals"]

            cur = conn.execute(
                """
                INSERT INTO workload_snapshots (
                    branch_id, semester_number, term_type, academic_year, timeline_label, effective_date,
                    revision_note, curriculum_ref_id, total_students, division_capacity,
                    min_new_division_students, total_divisions, per_div_theory_hours, per_div_lab_hours,
                    per_div_total_hours, overall_theory_hours, overall_lab_hours,
                    overall_total_hours, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    branch_id,
                    prep["sem"],
                    prep["term_type"],
                    prep["academic_year"],
                    prep["clean_label"],
                    prep["clean_date"],
                    revision_note.strip(),
                    prep["curriculum_ref_id"],
                    div_info["total_students"],
                    div_info["division_capacity"],
                    div_info["min_new_division_students"],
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
            self._insert_snapshot_subjects(conn, snapshot_id, prep["computed"]["subjects"])

        loaded = self.get_snapshot(snapshot_id)
        assert loaded is not None
        return loaded

    def update_snapshot(
        self,
        snapshot_id: int,
        branch_id: int,
        semester_number: int,
        total_students: int,
        division_capacity: int,
        subjects: list[dict[str, Any]],
        timeline_label: str = "",
        effective_date: str = "",
        revision_note: str = "",
        curriculum_ref_id: int | None = None,
        min_new_division_students: int | None = None,
    ) -> dict[str, Any] | None:
        """Update an existing calculation snapshot in place without creating duplicates."""
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM workload_snapshots WHERE id = ?", (snapshot_id,)
            ).fetchone()
            if not existing:
                return None

            prep = self._prepare_snapshot_payload(
                conn,
                branch_id=branch_id,
                semester_number=semester_number,
                total_students=total_students,
                division_capacity=division_capacity,
                subjects=subjects,
                timeline_label=timeline_label,
                effective_date=effective_date,
                curriculum_ref_id=curriculum_ref_id,
                min_new_division_students=min_new_division_students,
                exclude_snapshot_id=snapshot_id,
            )
            div_info = prep["computed"]["division_info"]
            totals = prep["computed"]["totals"]

            conn.execute(
                """
                UPDATE workload_snapshots
                SET branch_id = ?, semester_number = ?, term_type = ?, academic_year = ?,
                    timeline_label = ?, effective_date = ?, revision_note = ?,
                    curriculum_ref_id = ?, total_students = ?, division_capacity = ?,
                    min_new_division_students = ?, total_divisions = ?,
                    per_div_theory_hours = ?, per_div_lab_hours = ?, per_div_total_hours = ?,
                    overall_theory_hours = ?, overall_lab_hours = ?, overall_total_hours = ?
                WHERE id = ?
                """,
                (
                    branch_id,
                    prep["sem"],
                    prep["term_type"],
                    prep["academic_year"],
                    prep["clean_label"],
                    prep["clean_date"],
                    revision_note.strip(),
                    prep["curriculum_ref_id"],
                    div_info["total_students"],
                    div_info["division_capacity"],
                    div_info["min_new_division_students"],
                    div_info["total_divisions"],
                    totals["per_div_theory_hours"],
                    totals["per_div_lab_hours"],
                    totals["per_div_total_hours"],
                    totals["overall_theory_hours"],
                    totals["overall_lab_hours"],
                    totals["overall_total_hours"],
                    snapshot_id,
                ),
            )
            conn.execute("DELETE FROM snapshot_subjects WHERE snapshot_id = ?", (snapshot_id,))
            self._insert_snapshot_subjects(conn, snapshot_id, prep["computed"]["subjects"])

        return self.get_snapshot(snapshot_id)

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

    def get_fet_overview(self, term_type: str | None = None) -> dict[str, Any]:
        """Aggregate latest workload grouped by department and compare against Faculty Meta capacity."""
        clean_term = (term_type or "").strip()
        term_filter_sql = ""
        if clean_term.lower() in ("odd", "odd term"):
            normalized_term = "Odd Term"
            term_filter_sql = " AND (ws.semester_number % 2 = 1)"
        elif clean_term.lower() in ("even", "even term"):
            normalized_term = "Even Term"
            term_filter_sql = " AND (ws.semester_number % 2 = 0)"
        else:
            normalized_term = "All Terms"

        with self.connect() as conn:
            branches = self.list_branches()
            latest_rows = conn.execute(
                f"""
                SELECT ws.*,
                       b.code AS branch_code,
                       b.name AS branch_name,
                       b.category AS branch_category,
                       b.programme_level AS programme_level,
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
                {term_filter_sql}
                ORDER BY b.id ASC, ws.semester_number ASC
                """
            ).fetchall()
            latest_list = [dict(r) for r in latest_rows]

            faculty_rows = conn.execute(
                """
                SELECT branch_id,
                       COUNT(*) AS faculty_count,
                       COALESCE(SUM(workload_hours), 0) AS faculty_capacity_hours
                FROM faculty_members
                GROUP BY branch_id
                """
            ).fetchall()
            faculty_by_branch: dict[int, dict[str, Any]] = {
                int(r["branch_id"]): {
                    "faculty_count": int(r["faculty_count"]),
                    "faculty_capacity_hours": round(float(r["faculty_capacity_hours"] or 0), 2),
                }
                for r in faculty_rows
            }

        semesters_by_branch: dict[int, list[dict[str, Any]]] = {}
        for row in latest_list:
            b_id = int(row["branch_id"])
            semesters_by_branch.setdefault(b_id, []).append(row)

        department_groups: list[dict[str, Any]] = []
        for branch in branches:
            b_id = int(branch["id"])
            sem_rows = semesters_by_branch.get(b_id, [])
            fac_info = faculty_by_branch.get(
                b_id, {"faculty_count": 0, "faculty_capacity_hours": 0.0}
            )
            if not sem_rows and fac_info["faculty_count"] == 0:
                continue

            dept_students = sum(int(r["total_students"]) for r in sem_rows)
            dept_divisions = sum(int(r["total_divisions"]) for r in sem_rows)
            dept_theory = round(sum(float(r["overall_theory_hours"]) for r in sem_rows), 2)
            dept_lab = round(sum(float(r["overall_lab_hours"]) for r in sem_rows), 2)
            dept_total = round(sum(float(r["overall_total_hours"]) for r in sem_rows), 2)
            cap_hours = round(float(fac_info["faculty_capacity_hours"]), 2)
            diff_hours = round(cap_hours - dept_total, 2)

            if diff_hours > 0:
                status = "Surplus"
            elif diff_hours < 0:
                status = "Shortage"
            else:
                status = "Balanced"

            sem_nums = [str(r["semester_number"]) for r in sem_rows]
            department_groups.append(
                {
                    "branch_id": b_id,
                    "branch_code": branch["code"],
                    "branch_name": branch["name"],
                    "category": branch.get("category", "FET"),
                    "programme_level": branch.get("programme_level", "B.Tech"),
                    "semester_count": len(sem_rows),
                    "semester_labels": f"Sem {', '.join(sem_nums)}" if sem_nums else "No term sems",
                    "semesters": sem_rows,
                    "total_students": dept_students,
                    "total_divisions": dept_divisions,
                    "overall_theory_hours": dept_theory,
                    "overall_lab_hours": dept_lab,
                    "overall_total_hours": dept_total,
                    "faculty_count": fac_info["faculty_count"],
                    "faculty_capacity_hours": cap_hours,
                    "difference_hours": diff_hours,
                    "capacity_status": status,
                }
            )

        total_students = sum(r["total_students"] for r in latest_list)
        total_divisions = sum(r["total_divisions"] for r in latest_list)
        total_overall_theory = round(sum(r["overall_theory_hours"] for r in latest_list), 2)
        total_overall_lab = round(sum(r["overall_lab_hours"] for r in latest_list), 2)
        total_overall_hours = round(sum(r["overall_total_hours"] for r in latest_list), 2)
        total_faculty_count = sum(d["faculty_count"] for d in department_groups)
        total_faculty_capacity = round(sum(d["faculty_capacity_hours"] for d in department_groups), 2)
        grand_diff = round(total_faculty_capacity - total_overall_hours, 2)

        return {
            "faculty": "FACULTY OF ENGINEERING AND TECHNOLOGY",
            "term_type": normalized_term,
            "branch_count": len(branches),
            "active_department_count": len(department_groups),
            "configured_branch_semesters": len(latest_list),
            "total_students": total_students,
            "total_divisions": total_divisions,
            "overall_theory_hours": total_overall_theory,
            "overall_lab_hours": total_overall_lab,
            "overall_total_hours": total_overall_hours,
            "total_faculty_count": total_faculty_count,
            "total_faculty_capacity_hours": total_faculty_capacity,
            "grand_difference_hours": grand_diff,
            "department_groups": department_groups,
            "latest_semesters": latest_list,
        }
