# Parul’s Hayagriva

**Tagline:** *Calculations for Great Academic Experience*

An academic teaching-workload engine for the **Faculty of Engineering and Technology (FET)** built with **HTML, CSS, vanilla JavaScript, and a zero-dependency Python 3 + SQLite backend**, structured for future AI agent integration.

---

## Core Calculation Rules (Per Week)

1. **Division Allocation**
   - `Total Divisions = ceil(Students Enrolled / Division Capacity)`
   - Example: `3000` students with `75` capacity per division = `40` divisions.
2. **Per-Subject Weekly Teaching Hours (1 Division)**
   - **Theory Teaching Hours (1 Div)** = `Theory Credits × 1`
   - **Lab Teaching Hours (1 Div)** = `Lab Credits × 2 × Lab Batches per Division`
   - **Individual Summation (1 Div)** = `Theory Teaching Hours + Lab Teaching Hours`
3. **Overall Teaching Hours (All Divisions)**
   - **Overall Theory Hours** = `Theory Teaching Hours (1 Div) × Total Divisions`
   - **Overall Lab Hours** = `Lab Teaching Hours (1 Div) × Total Divisions`
   - **Overall Total Hours** = `(Theory + Lab Hours per Div) × Total Divisions`

---

## Quick Start

From `C:\Users\kuchi\.gemini\antigravity\scratch\paruls-hayagriva`:

```bash
python app.py
```

The server launches at `http://127.0.0.1:8000` with zero external `pip` dependencies required (Python 3.10+ standard library + SQLite).

### Run Unit Tests

```bash
python -m unittest discover -s tests -v
```

---

## Features Implemented

- **FET Branches & Semester Menu**: Pre-configured with 13 engineering branches under *Faculty of Engineering and Technology* (plus custom branch creation) and Semester 1–8 navigation.
- **Live Workload Matrix**: Instant calculation of per-division and all-division theory, lab, and total weekly teaching hours, with CSV import and 1-click sample loading.
- **SQLite Timeline Persistence**: Save timestamped workload snapshots with academic term, effective date, and revision notes.
- **Government Curriculum References**: Upload and archive AICTE/UGC/NEP/GTU/BoS documents (PDF, CSV, XLSX, DOCX, images) and link them to timeline calculations.
- **Multi-Format Exports**:
  - Genuine **Excel (`.xlsx`)** workbook
  - Landscape A4 **PDF (`.pdf`)** report + clean **Print View**
  - **CSV (`.csv`)** & **Copy for Google Sheets (TSV)**
- **Future AI Agent Ready**: `backend/agent_bridge.py` exposes `AcademicAgentPlugin`, `/api/agent/status`, and `/api/agent/context` in standby mode for future LLM/agent attachment.
