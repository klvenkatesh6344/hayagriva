"""Pure-Python HTTP server and REST API for Parul's Hayagriva."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import shutil
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .agent_bridge import AgentBridge
from .calculator import calculate_semester_workload, parse_faculty_csv, parse_subjects_csv
from .database import DuplicateCalculationError, HayagrivaDatabase
from .exporters import (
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

MAX_JSON_BODY = 32 * 1024 * 1024  # 32 MB (supports base64 curriculum uploads)

CAMPUS_ASSET_SOURCES: dict[str, Path] = {
    "pu-logo.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797343080986_c1a6ef04.jpg"),
    "pu-fet-entrance.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797344353493_1c16d36f.jpg"),
    "pu-lab.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797344409973_ab2aa880.jpg"),
    "pu-panorama.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797344538285_e021ef04.jpg"),
    "pu-gate.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797341922790_841d5f01.jpg"),
    "pu-brick.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797342001553_218a3513.jpg"),
    "pu-campus.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797341974569_de5dc119.jpg"),
    "pu-bhagat.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797341988528_f1d232dd.jpg"),
    "pu-garden.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797342025222_9951fad4.jpg"),
    "pu-wepu.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797342069996_5a5dcb4e.jpg"),
    "pu-sunset.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797342086944_2a70cef2.jpg"),
    "pu-grounds.jpg": Path(r"C:/Users/kuchi/.gemini/antigravity/brain/c2214b3d-6d55-41f2-88ca-c9b229bf16b0/.user_uploaded/media_1797342145278_84e3da89.jpg"),
}


def _sync_university_assets(frontend_dir: Path) -> None:
    assets_dir = frontend_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for dest_name, src_path in CAMPUS_ASSET_SOURCES.items():
        dest_path = assets_dir / dest_name
        if not dest_path.exists() and src_path.is_file():
            try:
                shutil.copy2(src_path, dest_path)
            except OSError:
                pass


class HayagrivaAppContext:
    def __init__(self, frontend_dir: Path, data_dir: Path) -> None:
        self.frontend_dir = frontend_dir.resolve()
        _sync_university_assets(self.frontend_dir)
        self.db = HayagrivaDatabase(data_dir)
        self.agent_bridge = AgentBridge(self.db)


def make_handler(ctx: HayagrivaAppContext) -> type[BaseHTTPRequestHandler]:
    class HayagrivaHandler(BaseHTTPRequestHandler):
        server_version = "ParulsHayagriva/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Clean concise request logging
            print(f"[Hayagriva] {self.address_string()} - {fmt % args}")

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(
            self,
            status: int,
            data: bytes,
            content_type: str,
            download_filename: str | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if download_filename:
                safe_fn = re.sub(r'[^A-Za-z0-9._-]', "_", download_filename)
                self.send_header(
                    "Content-Disposition", f'attachment; filename="{safe_fn}"'
                )
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            if length > MAX_JSON_BODY:
                raise ValueError("Request payload exceeds 32 MB limit.")
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON payload: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError("Expected a JSON object.")
            return parsed

        def _serve_static(self, rel_path: str) -> None:
            clean = rel_path.lstrip("/") or "index.html"
            target = (ctx.frontend_dir / clean).resolve()
            if not str(target).startswith(str(ctx.frontend_dir)) or not target.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Resource not found."})
                return
            mime, _ = mimetypes.guess_type(str(target))
            if target.suffix.lower() == ".svg":
                mime = "image/svg+xml"
            self._send_bytes(
                HTTPStatus.OK,
                target.read_bytes(),
                f"{mime or 'application/octet-stream'}; charset=utf-8"
                if (mime or "").startswith("text/") or mime in ("application/javascript", "application/json")
                else (mime or "application/octet-stream"),
            )

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            try:
                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, {"status": "ok", "app": "Parul's Hayagriva"})
                    return

                if path == "/api/branches":
                    self._send_json(HTTPStatus.OK, {"branches": ctx.db.list_branches()})
                    return

                if path == "/api/overview":
                    term_filter = qs.get("term", [None])[0]
                    self._send_json(HTTPStatus.OK, ctx.db.get_fet_overview(term_filter))
                    return

                if path in ("/api/overview/export/xlsx", "/api/overview/export/pdf"):
                    term_filter = qs.get("term", ["Odd Term"])[0]
                    ov = ctx.db.get_fet_overview(term_filter)
                    safe_term = re.sub(r"[^A-Za-z0-9]+", "_", ov["term_type"]).strip("_")
                    stem = f"Hayagriva_FET_Overview_{safe_term}"
                    if path.endswith("/xlsx"):
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_overview_xlsx(ov),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            f"{stem}.xlsx",
                        )
                    else:
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_overview_pdf(ov),
                            "application/pdf",
                            f"{stem}.pdf",
                        )
                    return

                if path in ("/api/overview/department/export/xlsx", "/api/overview/department/export/pdf"):
                    if "branch_id" not in qs or not qs["branch_id"][0]:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "branch_id query parameter is required."})
                        return
                    b_id = int(qs["branch_id"][0])
                    branch = ctx.db.get_branch(b_id)
                    if not branch:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Department branch not found."})
                        return
                    term_filter = qs.get("term", ["Odd Term"])[0]
                    ov = ctx.db.get_fet_overview(term_filter)
                    group = next(
                        (g for g in ov["department_groups"] if int(g["branch_id"]) == b_id),
                        {
                            "branch_id": b_id,
                            "branch_code": branch["code"],
                            "branch_name": branch["name"],
                            "semester_labels": "No term sems",
                            "semesters": [],
                            "total_students": 0,
                            "total_divisions": 0,
                            "overall_theory_hours": 0.0,
                            "overall_lab_hours": 0.0,
                            "overall_total_hours": 0.0,
                            "faculty_count": 0,
                            "faculty_capacity_hours": 0.0,
                            "difference_hours": 0.0,
                            "capacity_status": "Balanced",
                        },
                    )
                    members = ctx.db.list_faculty(b_id)
                    safe_term = re.sub(r"[^A-Za-z0-9]+", "_", ov["term_type"]).strip("_")
                    stem = f"Hayagriva_{branch['code']}_{safe_term}_Workload_vs_Capacity"
                    if path.endswith("/xlsx"):
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_department_overview_xlsx(group, ov["term_type"], members),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            f"{stem}.xlsx",
                        )
                    else:
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_department_overview_pdf(group, ov["term_type"], members),
                            "application/pdf",
                            f"{stem}.pdf",
                        )
                    return

                if path == "/api/faculty":
                    b_id = int(qs["branch_id"][0]) if "branch_id" in qs and qs["branch_id"][0] else None
                    self._send_json(HTTPStatus.OK, {"faculty": ctx.db.list_faculty(b_id)})
                    return

                if path in ("/api/faculty/export/xlsx", "/api/faculty/export/pdf"):
                    if "branch_id" not in qs or not qs["branch_id"][0]:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "branch_id query parameter is required."})
                        return
                    b_id = int(qs["branch_id"][0])
                    branch = ctx.db.get_branch(b_id)
                    if not branch:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Department branch not found."})
                        return
                    members = ctx.db.list_faculty(b_id)
                    stem = f"Hayagriva_{branch['code']}_Faculty_Meta"
                    if path.endswith("/xlsx"):
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_faculty_xlsx(branch, members),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            f"{stem}.xlsx",
                        )
                    else:
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_faculty_pdf(branch, members),
                            "application/pdf",
                            f"{stem}.pdf",
                        )
                    return

                if path == "/api/snapshots":
                    b_id = int(qs["branch_id"][0]) if "branch_id" in qs and qs["branch_id"][0] else None
                    sem = int(qs["semester"][0]) if "semester" in qs and qs["semester"][0] else None
                    self._send_json(HTTPStatus.OK, {"snapshots": ctx.db.list_timeline(b_id, sem)})
                    return

                if path == "/api/snapshots/latest":
                    b_id = int(qs["branch_id"][0])
                    sem = int(qs["semester"][0])
                    snap = ctx.db.get_latest_snapshot(b_id, sem)
                    self._send_json(HTTPStatus.OK, {"snapshot": snap})
                    return

                m_snap = re.fullmatch(r"/api/snapshots/(\d+)", path)
                if m_snap:
                    snap = ctx.db.get_snapshot(int(m_snap.group(1)))
                    if not snap:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Snapshot not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"snapshot": snap})
                    return

                if path == "/api/curriculum":
                    b_code = qs.get("branch_code", [None])[0]
                    sem = int(qs["semester"][0]) if "semester" in qs and qs["semester"][0] else None
                    self._send_json(
                        HTTPStatus.OK,
                        {"references": ctx.db.list_curriculum_refs(b_code, sem)},
                    )
                    return

                m_dl = re.fullmatch(r"/api/curriculum/(\d+)/download", path)
                if m_dl:
                    ref = ctx.db.get_curriculum_ref(int(m_dl.group(1)))
                    if not ref or not ref.get("stored_filename"):
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Attached curriculum file not found."})
                        return
                    uploads_root = ctx.db.uploads_dir.resolve()
                    file_path = (uploads_root / ref["stored_filename"]).resolve()
                    if not str(file_path).startswith(str(uploads_root)) or not file_path.is_file():
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "File missing from storage."})
                        return
                    self._send_bytes(
                        HTTPStatus.OK,
                        file_path.read_bytes(),
                        ref.get("mime_type") or "application/octet-stream",
                        download_filename=ref.get("file_name") or ref["stored_filename"],
                    )
                    return

                if path == "/api/agent/status":
                    self._send_json(HTTPStatus.OK, ctx.agent_bridge.status())
                    return

                if path == "/api/agent/context":
                    b_id = int(qs["branch_id"][0]) if "branch_id" in qs and qs["branch_id"][0] else None
                    sem = int(qs["semester"][0]) if "semester" in qs and qs["semester"][0] else None
                    self._send_json(HTTPStatus.OK, ctx.agent_bridge.build_context(b_id, sem))
                    return

                if not path.startswith("/api/"):
                    self._serve_static(path)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint."})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            try:
                data = self._read_json_body()

                if path == "/api/branches":
                    created = ctx.db.create_branch(
                        code=str(data.get("code", "")),
                        name=str(data.get("name", "")),
                        description=str(data.get("description", "")),
                        total_semesters=int(data.get("total_semesters", 8)),
                        category=str(data.get("category", "Computing & AI")),
                        programme_level=str(data.get("programme_level", "B.Tech")),
                    )
                    self._send_json(HTTPStatus.CREATED, {"branch": created})
                    return

                if path == "/api/calculate":
                    result = calculate_semester_workload(
                        total_students=int(data.get("total_students", 0)),
                        division_capacity=int(data.get("division_capacity", 60)),
                        subjects=list(data.get("subjects") or []),
                        min_new_division_students=(
                            int(data["min_new_division_students"])
                            if data.get("min_new_division_students") not in (None, "", 0)
                            else None
                        ),
                    )
                    self._send_json(HTTPStatus.OK, result)
                    return

                if path == "/api/import-csv":
                    csv_text = str(data.get("csv_text", ""))
                    subjects = parse_subjects_csv(csv_text)
                    self._send_json(HTTPStatus.OK, {"subjects": subjects})
                    return

                if path == "/api/snapshots":
                    saved = ctx.db.save_snapshot(
                        branch_id=int(data["branch_id"]),
                        semester_number=int(data["semester_number"]),
                        total_students=int(data.get("total_students", 0)),
                        division_capacity=int(data.get("division_capacity", 60)),
                        subjects=list(data.get("subjects") or []),
                        timeline_label=str(data.get("timeline_label", "")),
                        effective_date=str(data.get("effective_date", "")),
                        revision_note=str(data.get("revision_note", "")),
                        curriculum_ref_id=(
                            int(data["curriculum_ref_id"])
                            if data.get("curriculum_ref_id")
                            else None
                        ),
                        min_new_division_students=(
                            int(data["min_new_division_students"])
                            if data.get("min_new_division_students") not in (None, "", 0)
                            else None
                        ),
                    )
                    self._send_json(HTTPStatus.CREATED, {"snapshot": saved})
                    return

                if path == "/api/faculty":
                    created_fac = ctx.db.create_faculty(
                        branch_id=int(data["branch_id"]),
                        designation=str(data.get("designation", "")),
                        name=str(data.get("name", "")),
                        mis_id=str(data.get("mis_id", "")),
                        workload_hours=float(data.get("workload_hours", 0) or 0),
                        remarks=str(data.get("remarks", "")),
                    )
                    self._send_json(HTTPStatus.CREATED, {"member": created_fac})
                    return

                if path == "/api/faculty/import-csv":
                    b_id = int(data["branch_id"])
                    parsed_rows = parse_faculty_csv(str(data.get("csv_text", "")))
                    created_list = ctx.db.bulk_create_faculty(b_id, parsed_rows)
                    self._send_json(
                        HTTPStatus.CREATED,
                        {"imported_count": len(created_list), "faculty": created_list},
                    )
                    return

                if path == "/api/curriculum":
                    b64 = str(data.get("content_base64") or "")
                    file_bytes = base64.b64decode(b64) if b64 else None
                    created_ref = ctx.db.save_curriculum_ref(
                        title=str(data.get("title", "")),
                        authority=str(data.get("authority", "")),
                        effective_date=str(data.get("effective_date", "")),
                        academic_year=str(data.get("academic_year", "")),
                        branch_code=str(data.get("branch_code", "ALL")),
                        semester_number=int(data.get("semester_number", 0) or 0),
                        notes=str(data.get("notes", "")),
                        file_name=str(data.get("file_name", "")),
                        file_bytes=file_bytes,
                        mime_type=str(data.get("mime_type", "application/octet-stream")),
                    )
                    self._send_json(HTTPStatus.CREATED, {"reference": created_ref})
                    return

                if path in ("/api/export/csv", "/api/export/xlsx", "/api/export/pdf"):
                    export_payload = self._resolve_export_payload(data)
                    b_code = export_payload.get("branch_code", "FET")
                    sem = export_payload.get("semester_number", 1)
                    stem = f"Hayagriva_{b_code}_Sem{sem}"

                    if path.endswith("/csv"):
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_csv(export_payload),
                            "text/csv; charset=utf-8",
                            f"{stem}.csv",
                        )
                    elif path.endswith("/xlsx"):
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_xlsx(export_payload),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            f"{stem}.xlsx",
                        )
                    else:
                        self._send_bytes(
                            HTTPStatus.OK,
                            export_pdf(export_payload),
                            "application/pdf",
                            f"{stem}.pdf",
                        )
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint."})
            except DuplicateCalculationError as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
            except (KeyError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                data = self._read_json_body()
                m_snap = re.fullmatch(r"/api/snapshots/(\d+)", path)
                if m_snap:
                    updated_snap = ctx.db.update_snapshot(
                        snapshot_id=int(m_snap.group(1)),
                        branch_id=int(data["branch_id"]),
                        semester_number=int(data["semester_number"]),
                        total_students=int(data.get("total_students", 0)),
                        division_capacity=int(data.get("division_capacity", 60)),
                        subjects=list(data.get("subjects") or []),
                        timeline_label=str(data.get("timeline_label", "")),
                        effective_date=str(data.get("effective_date", "")),
                        revision_note=str(data.get("revision_note", "")),
                        curriculum_ref_id=(
                            int(data["curriculum_ref_id"])
                            if data.get("curriculum_ref_id")
                            else None
                        ),
                        min_new_division_students=(
                            int(data["min_new_division_students"])
                            if data.get("min_new_division_students") not in (None, "", 0)
                            else None
                        ),
                    )
                    if not updated_snap:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Snapshot not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"snapshot": updated_snap})
                    return

                m_fac = re.fullmatch(r"/api/faculty/(\d+)", path)
                if m_fac:
                    updated = ctx.db.update_faculty(
                        faculty_id=int(m_fac.group(1)),
                        designation=str(data.get("designation", "")),
                        name=str(data.get("name", "")),
                        mis_id=str(data.get("mis_id", "")),
                        workload_hours=float(data.get("workload_hours", 0) or 0),
                        remarks=str(data.get("remarks", "")),
                    )
                    if not updated:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Faculty member not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"member": updated})
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint."})
            except DuplicateCalculationError as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
            except (KeyError, ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_DELETE(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                m_branch = re.fullmatch(r"/api/branches/(\d+)", path)
                if m_branch:
                    deleted = ctx.db.delete_branch(int(m_branch.group(1)))
                    if not deleted:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Branch not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True})
                    return

                m_snap = re.fullmatch(r"/api/snapshots/(\d+)", path)
                if m_snap:
                    deleted = ctx.db.delete_snapshot(int(m_snap.group(1)))
                    if not deleted:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Snapshot not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True})
                    return

                m_ref = re.fullmatch(r"/api/curriculum/(\d+)", path)
                if m_ref:
                    deleted = ctx.db.delete_curriculum_ref(int(m_ref.group(1)))
                    if not deleted:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Reference not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True})
                    return

                m_fac = re.fullmatch(r"/api/faculty/(\d+)", path)
                if m_fac:
                    deleted = ctx.db.delete_faculty(int(m_fac.group(1)))
                    if not deleted:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Faculty member not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"deleted": True})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint."})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def _resolve_export_payload(self, data: dict[str, Any]) -> dict[str, Any]:
            if data.get("snapshot_id"):
                snap = ctx.db.get_snapshot(int(data["snapshot_id"]))
                if not snap:
                    raise ValueError("Snapshot not found for export.")
                return snap

            branch_id = data.get("branch_id")
            branch = ctx.db.get_branch(int(branch_id)) if branch_id else None
            computed = calculate_semester_workload(
                total_students=int(data.get("total_students", 0)),
                division_capacity=int(data.get("division_capacity", 60)),
                subjects=list(data.get("subjects") or []),
                min_new_division_students=(
                    int(data["min_new_division_students"])
                    if data.get("min_new_division_students") not in (None, "", 0)
                    else None
                ),
            )
            ref_id = data.get("curriculum_ref_id")
            ref = ctx.db.get_curriculum_ref(int(ref_id)) if ref_id else None

            return {
                "faculty_name": "FACULTY OF ENGINEERING AND TECHNOLOGY",
                "branch_code": branch["code"] if branch else data.get("branch_code", "FET"),
                "branch_name": branch["name"] if branch else data.get("branch_name", "Engineering Branch"),
                "semester_number": int(data.get("semester_number", 1)),
                "timeline_label": data.get("timeline_label", "Live Worksheet"),
                "effective_date": data.get("effective_date", ""),
                "curriculum_title": ref["title"] if ref else data.get("curriculum_title", "None linked"),
                "curriculum_authority": ref["authority"] if ref else "",
                "division_info": computed["division_info"],
                "subjects": computed["subjects"],
                "totals": computed["totals"],
            }

    return HayagrivaHandler


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    base_dir: Path | None = None,
) -> None:
    root = (base_dir or Path(__file__).resolve().parent.parent).resolve()
    ctx = HayagrivaAppContext(
        frontend_dir=root / "frontend",
        data_dir=root / "data",
    )
    server = ThreadingHTTPServer((host, port), make_handler(ctx))
    print(f"Parul's Hayagriva running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Parul's Hayagriva.")
    finally:
        server.server_close()
