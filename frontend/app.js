(() => {
  "use strict";

  const SAMPLE_SUBJECTS = [
    { subject_code: "CS301", subject_name: "Data Structure Algorithms", theory_credits: 4, lab_credits: 2, lab_batches: 2 },
    { subject_code: "CS302", subject_name: "Operating System", theory_credits: 3, lab_credits: 1, lab_batches: 2 },
    { subject_code: "CS303", subject_name: "Data Base Management System", theory_credits: 3, lab_credits: 1, lab_batches: 2 },
    { subject_code: "MA301", subject_name: "Mathematics", theory_credits: 3, lab_credits: 0, lab_batches: 2 },
    { subject_code: "HS301", subject_name: "Professional Skills", theory_credits: 2, lab_credits: 0, lab_batches: 2 },
  ];

  const FACULTY_DESIGNATIONS = [
    "Professor",
    "Associate Professor",
    "Assistant Professor",
    "Technical Trainer",
    "Lecturer",
  ];

  function getSemesterTerm(sem) {
    return Number(sem) % 2 === 1 ? "Odd Term" : "Even Term";
  }

  function defaultTimelineForSem(sem) {
    const yr = new Date().getFullYear();
    return `AY ${yr}-${String(yr + 1).slice(-2)} • ${getSemesterTerm(sem)}`;
  }

  const state = {
    activePage: "branches",
    navHistory: [],
    branches: [],
    selectedCategory: "ALL",
    selectedBranchId: null,
    selectedSemester: 1,
    totalStudents: 3000,
    divisionCapacity: 75,
    minNewDiv: 0,
    timelineLabel: defaultTimelineForSem(1),
    effectiveDate: new Date().toISOString().slice(0, 10),
    curriculumRefId: "",
    revisionNote: "",
    subjects: structuredClone(SAMPLE_SUBJECTS),
    references: [],
    branchSnapshots: [],
    loadedSnapshotId: null,
    overviewTerm: "Odd Term",
    overviewData: null,
    overviewSemFilter: "",
    facultyMembers: [],
    facultyCategory: "ALL",
    openFacultyForms: new Set(),
    expandedFacultyDepts: new Set(),
    editingFacultyByBranch: {},
  };

  const $ = (id) => document.getElementById(id);

  function fmt(n) {
    const val = Number(n || 0);
    return Number.isInteger(val) ? String(val) : val.toFixed(2);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg, isError = false) {
    const toast = $("toast");
    toast.textContent = msg;
    toast.style.borderLeftColor = isError ? "#e31e3c" : "var(--gold)";
    toast.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => toast.classList.add("hidden"), isError ? 5500 : 3200);
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const contentType = res.headers.get("Content-Type") || "";
    if (!res.ok) {
      let errMsg = `HTTP ${res.status}`;
      if (contentType.includes("application/json")) {
        const j = await res.json();
        errMsg = j.error || errMsg;
      }
      throw new Error(errMsg);
    }
    return contentType.includes("application/json") ? res.json() : res;
  }

  /* ---------------- Multi-Page Navigation & Backtrack ---------------- */
  function navigateTo(pageName, { recordHistory = true } = {}) {
    if (recordHistory && state.activePage && state.activePage !== pageName) {
      state.navHistory.push({
        page: state.activePage,
        branchId: state.selectedBranchId,
        semester: state.selectedSemester,
      });
    }
    state.activePage = pageName;

    document.querySelectorAll(".page-section").forEach((el) => {
      el.classList.toggle("active", el.id === `page-${pageName}`);
    });

    const navTarget =
      pageName === "semesters" || pageName === "calculator" ? "branches" : pageName;
    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.nav === navTarget);
    });

    window.scrollTo({ top: 0, behavior: "smooth" });

    if (pageName === "branches") loadBranches();
    if (pageName === "timeline") loadTimeline();
    if (pageName === "curriculum") loadCurriculumRefs();
    if (pageName === "faculty") loadFacultyMeta();
    if (pageName === "overview") loadOverview();
  }

  async function goBack() {
    const prev = state.navHistory.pop();
    if (!prev) {
      if (state.activePage === "calculator") {
        await openBranchSemesters(state.selectedBranchId, { recordHistory: false });
      } else {
        navigateTo("branches", { recordHistory: false });
      }
      return;
    }

    if (prev.page === "semesters" && prev.branchId) {
      await openBranchSemesters(prev.branchId, { recordHistory: false });
    } else if (prev.page === "calculator" && prev.branchId) {
      await openCalculator(prev.branchId, prev.semester, { recordHistory: false });
    } else {
      navigateTo(prev.page, { recordHistory: false });
    }
  }

  /* ---------------- Page 1: Branch Directory ---------------- */
  async function loadBranches() {
    const data = await api("/api/branches");
    state.branches = data.branches;
    $("hero-branch-count").textContent = String(state.branches.length);
    renderBranchGrid();
    populateBranchDropdowns();
  }

  function renderBranchGrid() {
    const q = $("branch-search").value.trim().toLowerCase();
    const grid = $("branch-card-grid");
    grid.innerHTML = "";

    const filtered = state.branches.filter((b) => {
      const catOk =
        state.selectedCategory === "ALL" || (b.category || "") === state.selectedCategory;
      const searchOk =
        !q ||
        b.code.toLowerCase().includes(q) ||
        b.name.toLowerCase().includes(q) ||
        (b.description || "").toLowerCase().includes(q);
      return catOk && searchOk;
    });

    if (!filtered.length) {
      grid.innerHTML = `<p class="muted">No branches matched "${escapeHtml(q)}".</p>`;
      return;
    }

    filtered.forEach((b) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "branch-card";
      card.innerHTML = `
        <div>
          <div class="branch-card-top">
            <div>
              <span class="code-chip">${escapeHtml(b.code)}</span>
              <span class="level-pill">${escapeHtml(b.programme_level || "B.Tech")}</span>
            </div>
            <span class="sem-badge">${b.configured_semesters}/${b.total_semesters} sems</span>
          </div>
          <h3>${escapeHtml(b.name)}</h3>
          <p>${escapeHtml(b.description || "Faculty of Engineering and Technology")}</p>
        </div>
        <div class="branch-card-cta">
          <span>Select Semester &amp; Calculate</span>
          <span>&rarr;</span>
        </div>
      `;
      card.addEventListener("click", () => openBranchSemesters(b.id));
      grid.appendChild(card);
    });
  }

  function populateBranchDropdowns() {
    const branchOpts = state.branches
      .map((b) => `<option value="${b.id}">${escapeHtml(b.code)} — ${escapeHtml(b.name)}</option>`)
      .join("");
    $("timeline-branch-filter").innerHTML = `<option value="">All FET Branches</option>${branchOpts}`;

    const codeOpts = state.branches
      .map((b) => `<option value="${escapeHtml(b.code)}">${escapeHtml(b.code)} — ${escapeHtml(b.name)}</option>`)
      .join("");
    $("ref-branch").innerHTML = `<option value="ALL">All FET Branches</option>${codeOpts}`;

    const semOpts = Array.from({ length: 8 }, (_, i) => `<option value="${i + 1}">Semester ${i + 1}</option>`).join("");
    $("timeline-sem-filter").innerHTML = `<option value="">All Semesters</option>${semOpts}`;
  }

  /* ---------------- Page 2: Semester Selection ---------------- */
  async function openBranchSemesters(branchId, { recordHistory = true } = {}) {
    if (!state.branches.length) await loadBranches();
    const branch = state.branches.find((b) => b.id === branchId) || state.branches[0];
    if (!branch) return;

    state.selectedBranchId = branch.id;
    const tl = await api(`/api/snapshots?branch_id=${branch.id}`);
    state.branchSnapshots = tl.snapshots || [];

    $("sem-crumb-branch").textContent = `${branch.code} — ${branch.name}`;
    $("sem-page-branch-title").textContent = `${branch.code} — ${branch.name}`;
    $("sem-page-branch-desc").textContent = branch.description || "Faculty of Engineering and Technology";
    $("delete-branch-btn").classList.toggle("hidden", Boolean(branch.is_default));

    const latestBySem = new Map();
    state.branchSnapshots.forEach((s) => {
      if (!latestBySem.has(s.semester_number)) {
        latestBySem.set(s.semester_number, s);
      }
    });

    const grid = $("semester-card-grid");
    grid.innerHTML = "";
    for (let sem = 1; sem <= branch.total_semesters; sem++) {
      const snap = latestBySem.get(sem);
      const term = getSemesterTerm(sem);
      const termCls = term === "Odd Term" ? "odd" : "even";
      const card = document.createElement("button");
      card.type = "button";
      card.className = `semester-card ${snap ? "configured" : ""}`;
      card.innerHTML = snap
        ? `
          <div>
            <div class="branch-card-top" style="margin-bottom:6px;">
              <div class="eyebrow">CONFIGURED &bull; ${escapeHtml(snap.timeline_label)}</div>
              <span class="term-badge ${termCls}">${term}</span>
            </div>
            <h3>Semester ${sem}</h3>
            <div class="semester-meta">
              <span>Students: <strong class="mono">${snap.total_students}</strong> &bull; Divisions: <strong class="mono">${snap.total_divisions}</strong></span>
              <span>Per-Div: <strong class="mono">${fmt(snap.per_div_total_hours)} hrs/wk</strong></span>
              <span>Overall: <strong class="mono">${fmt(snap.overall_total_hours)} hrs/wk</strong></span>
            </div>
          </div>
          <div class="branch-card-cta">
            <span>Open Calculator</span>
            <span>&rarr;</span>
          </div>
        `
        : `
          <div>
            <div class="branch-card-top" style="margin-bottom:6px;">
              <div class="eyebrow">NEW WORKSHEET</div>
              <span class="term-badge ${termCls}">${term}</span>
            </div>
            <h3>Semester ${sem}</h3>
            <div class="semester-meta">
              <span>No saved calculation yet.</span>
              <span>Click to enter student intake &amp; subjects.</span>
            </div>
          </div>
          <div class="branch-card-cta">
            <span>Configure Semester</span>
            <span>&rarr;</span>
          </div>
        `;
      card.addEventListener("click", () => openCalculator(branch.id, sem));
      grid.appendChild(card);
    }

    navigateTo("semesters", { recordHistory });
  }

  /* ---------------- Page 3: Workload Calculator ---------------- */
  async function openCalculator(branchId, sem, { recordHistory = true } = {}) {
    if (!state.branches.length) await loadBranches();
    const branch = state.branches.find((b) => b.id === branchId);
    if (!branch) return;

    state.selectedBranchId = branch.id;
    state.selectedSemester = sem;
    const term = getSemesterTerm(sem);
    const termBadge = $("calc-term-badge");
    termBadge.textContent = term;
    termBadge.className = `term-badge ${term === "Odd Term" ? "odd" : "even"}`;

    $("calc-crumb-branch-btn").textContent = branch.code;
    $("calc-crumb-sem").textContent = `Semester ${sem} (${term})`;
    $("calc-heading").textContent = `${branch.code} (${branch.name}) — Semester ${sem}`;
    $("calc-subheading").textContent = `${term} • ${branch.description || "Weekly teaching workload calculation"}`;
    $("print-timestamp").textContent = `Generated: ${new Date().toLocaleString()}`;

    const qSelect = $("quick-sem-select");
    qSelect.innerHTML = "";
    for (let s = 1; s <= branch.total_semesters; s++) {
      const opt = document.createElement("option");
      opt.value = String(s);
      opt.textContent = `Sem ${s} (${getSemesterTerm(s)})`;
      qSelect.appendChild(opt);
    }
    qSelect.value = String(sem);

    const res = await api(`/api/snapshots/latest?branch_id=${branch.id}&semester=${sem}`);
    if (res.snapshot) {
      applySnapshotToForm(res.snapshot);
    } else {
      state.loadedSnapshotId = null;
      state.timelineLabel = defaultTimelineForSem(sem);
      markUnsaved();
      syncFormInputs();
      renderSubjectsTable();
      renderCalculationOutputs();
    }

    navigateTo("calculator", { recordHistory });
  }

  function applySnapshotToForm(snap) {
    state.totalStudents = snap.total_students;
    state.divisionCapacity = snap.division_capacity;
    state.minNewDiv = snap.min_new_division_students || 0;
    state.timelineLabel = snap.timeline_label;
    state.effectiveDate = snap.effective_date;
    state.curriculumRefId = snap.curriculum_ref_id ? String(snap.curriculum_ref_id) : "";
    state.revisionNote = snap.revision_note || "";
    state.subjects = snap.subjects.map((s) => ({
      subject_code: s.subject_code || "",
      subject_name: s.subject_name,
      theory_credits: s.theory_credits,
      lab_credits: s.lab_credits,
      lab_batches: s.lab_batches,
    }));

    syncFormInputs();
    markSaved(snap);
    renderSubjectsTable();
    renderCalculationOutputs();
  }

  function syncFormInputs() {
    $("total-students").value = state.totalStudents;
    $("division-capacity").value = state.divisionCapacity;
    $("min-new-div").value = state.minNewDiv;
    $("timeline-label").value = state.timelineLabel;
    $("effective-date").value = state.effectiveDate;
    $("curriculum-ref-select").value = state.curriculumRefId;
    $("revision-note").value = state.revisionNote;
  }

  function computeLiveWorkload() {
    const students = Math.max(0, Math.round(Number(state.totalStudents) || 0));
    const capacity = Math.max(1, Math.round(Number(state.divisionCapacity) || 1));
    const autoThreshold = Math.ceil(capacity * 0.5);
    const rawMin = Math.round(Number(state.minNewDiv) || 0);
    const threshold = Math.max(1, Math.min(capacity, rawMin > 0 ? rawMin : autoThreshold));

    let totalDivisions = 0;
    let breakdown = "0 students enrolled";
    let packedRemainder = false;

    if (students > 0 && students <= capacity) {
      totalDivisions = 1;
      breakdown = `1 division × ${students} students`;
    } else if (students > capacity) {
      const baseDivs = Math.floor(students / capacity);
      const remainder = students % capacity;
      if (remainder === 0) {
        totalDivisions = baseDivs;
      } else if (remainder < threshold) {
        totalDivisions = baseDivs;
        packedRemainder = true;
      } else {
        totalDivisions = baseDivs + 1;
      }

      const avgFloor = Math.floor(students / totalDivisions);
      const extraCount = students % totalDivisions;
      if (extraCount === 0) {
        breakdown = `${totalDivisions} divisions × ${avgFloor} students`;
      } else {
        const lowCount = totalDivisions - extraCount;
        breakdown = `${totalDivisions} divisions (${extraCount} × ${avgFloor + 1} + ${lowCount} × ${avgFloor} students)`;
      }
      if (packedRemainder) {
        breakdown += ` • packed ${remainder} remainder (< ${threshold})`;
      }
    }

    const rows = state.subjects.map((s, idx) => {
      const tc = Math.max(0, Number(s.theory_credits) || 0);
      const lc = Math.max(0, Number(s.lab_credits) || 0);
      const batches = Math.max(0, Math.round(Number(s.lab_batches) || 0));

      const thDiv = tc * 1;
      const labDiv = lc * 1 * batches;
      const totDiv = thDiv + labDiv;

      return {
        sno: idx + 1,
        subject_code: s.subject_code || "",
        subject_name: s.subject_name || "",
        theory_credits: tc,
        lab_credits: lc,
        lab_batches: batches,
        theory_hours_per_div: thDiv,
        lab_hours_per_div: labDiv,
        total_hours_per_div: totDiv,
        overall_theory_hours: thDiv * totalDivisions,
        overall_lab_hours: labDiv * totalDivisions,
        overall_total_hours: totDiv * totalDivisions,
      };
    });

    const sum = (key) => rows.reduce((acc, r) => acc + r[key], 0);
    return {
      totalDivisions,
      breakdown,
      rows,
      totals: {
        theoryCredits: sum("theory_credits"),
        labCredits: sum("lab_credits"),
        perDivTheory: sum("theory_hours_per_div"),
        perDivLab: sum("lab_hours_per_div"),
        perDivTotal: sum("total_hours_per_div"),
        overallTheory: sum("overall_theory_hours"),
        overallLab: sum("overall_lab_hours"),
        overallTotal: sum("overall_total_hours"),
      },
    };
  }

  function renderCalculationOutputs() {
    const calc = computeLiveWorkload();
    $("total-divisions-display").textContent = String(calc.totalDivisions);
    $("division-breakdown-display").textContent = calc.breakdown;

    const tbody = $("subjects-tbody");
    const existingRows = tbody.querySelectorAll("tr");
    if (existingRows.length !== calc.rows.length) {
      renderSubjectsTable();
      return;
    }

    calc.rows.forEach((r, idx) => {
      const tr = existingRows[idx];
      tr.querySelector(".c-th-div").textContent = fmt(r.theory_hours_per_div);
      tr.querySelector(".c-lab-div").textContent = fmt(r.lab_hours_per_div);
      tr.querySelector(".c-tot-div").textContent = fmt(r.total_hours_per_div);
      tr.querySelector(".c-ov-th").textContent = fmt(r.overall_theory_hours);
      tr.querySelector(".c-ov-lab").textContent = fmt(r.overall_lab_hours);
      tr.querySelector(".c-ov-tot").textContent = fmt(r.overall_total_hours);
    });

    renderTableFooter(calc.totals);
    renderKpis(calc.totals);
  }

  function renderSubjectsTable() {
    const calc = computeLiveWorkload();
    const tbody = $("subjects-tbody");
    tbody.innerHTML = "";

    calc.rows.forEach((r, idx) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="num muted">${r.sno}</td>
        <td><input class="code-input" type="text" value="${escapeHtml(r.subject_code)}" placeholder="Code" data-field="subject_code" data-idx="${idx}"></td>
        <td><input class="name-input" type="text" value="${escapeHtml(r.subject_name)}" placeholder="Subject name" data-field="subject_name" data-idx="${idx}"></td>
        <td class="num"><input class="num-input" type="number" min="0" step="0.5" value="${r.theory_credits}" data-field="theory_credits" data-idx="${idx}"></td>
        <td class="num"><input class="num-input" type="number" min="0" step="0.5" value="${r.lab_credits}" data-field="lab_credits" data-idx="${idx}"></td>
        <td class="num"><input class="num-input" type="number" min="0" step="1" value="${r.lab_batches}" data-field="lab_batches" data-idx="${idx}"></td>
        <td class="num c-th-div">${fmt(r.theory_hours_per_div)}</td>
        <td class="num c-lab-div">${fmt(r.lab_hours_per_div)}</td>
        <td class="num c-tot-div"><strong>${fmt(r.total_hours_per_div)}</strong></td>
        <td class="num c-ov-th">${fmt(r.overall_theory_hours)}</td>
        <td class="num c-ov-lab">${fmt(r.overall_lab_hours)}</td>
        <td class="num col-emphasis c-ov-tot">${fmt(r.overall_total_hours)}</td>
        <td class="no-print"><button class="row-del-btn" type="button" title="Remove subject" data-del-idx="${idx}">&times;</button></td>
      `;
      tbody.appendChild(tr);
    });

    tbody.querySelectorAll("input").forEach((inp) => {
      inp.addEventListener("input", (e) => {
        const i = Number(e.target.dataset.idx);
        const field = e.target.dataset.field;
        state.subjects[i][field] =
          e.target.type === "number" ? Number(e.target.value || 0) : e.target.value;
        markUnsaved();
        renderCalculationOutputs();
      });
    });

    tbody.querySelectorAll("[data-del-idx]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const i = Number(e.currentTarget.dataset.delIdx);
        state.subjects.splice(i, 1);
        markUnsaved();
        renderSubjectsTable();
      });
    });

    renderTableFooter(calc.totals);
    renderKpis(calc.totals);
  }

  function renderTableFooter(t) {
    $("subjects-tfoot").innerHTML = `
      <tr>
        <td></td>
        <td></td>
        <td>GRAND TOTAL (PER WEEK)</td>
        <td class="num">${fmt(t.theoryCredits)}</td>
        <td class="num">${fmt(t.labCredits)}</td>
        <td class="num muted">—</td>
        <td class="num">${fmt(t.perDivTheory)}</td>
        <td class="num">${fmt(t.perDivLab)}</td>
        <td class="num">${fmt(t.perDivTotal)}</td>
        <td class="num">${fmt(t.overallTheory)}</td>
        <td class="num">${fmt(t.overallLab)}</td>
        <td class="num col-emphasis">${fmt(t.overallTotal)}</td>
        <td class="no-print"></td>
      </tr>
    `;
  }

  function renderKpis(t) {
    $("kpi-per-div-theory").textContent = fmt(t.perDivTheory);
    $("kpi-per-div-lab").textContent = fmt(t.perDivLab);
    $("kpi-overall-theory").textContent = fmt(t.overallTheory);
    $("kpi-overall-lab").textContent = fmt(t.overallLab);
    $("kpi-overall-total").textContent = fmt(t.overallTotal);
  }

  function syncSaveControlUI(isDirty) {
    const badge = $("snapshot-badge");
    const saveBtn = $("save-snapshot-btn");
    if (state.loadedSnapshotId) {
      if (isDirty) {
        badge.textContent = `Editing Snapshot #${state.loadedSnapshotId} (Unsaved edits)`;
        badge.className = "status-badge draft";
      } else {
        badge.textContent = `Saved Snapshot #${state.loadedSnapshotId}`;
        badge.className = "status-badge saved";
      }
      if (saveBtn) saveBtn.textContent = `Update Existing Calculation (#${state.loadedSnapshotId})`;
    } else {
      badge.textContent = "Unsaved Draft";
      badge.className = "status-badge draft";
      if (saveBtn) saveBtn.textContent = "Save Calculation to Timeline";
    }
  }

  function markUnsaved() {
    syncSaveControlUI(true);
  }

  function markSaved(snapshot) {
    state.loadedSnapshotId = snapshot.id;
    syncSaveControlUI(false);
  }

  /* ---------------- Curriculum References ---------------- */
  async function loadCurriculumRefs() {
    const data = await api("/api/curriculum");
    state.references = data.references;
    const sel = $("curriculum-ref-select");
    const prev = sel.value || state.curriculumRefId;
    sel.innerHTML = `<option value="">None linked</option>`;
    state.references.forEach((r) => {
      const opt = document.createElement("option");
      opt.value = String(r.id);
      opt.textContent = `${r.title} (${r.authority} • ${r.academic_year})`;
      sel.appendChild(opt);
    });
    sel.value = prev;
    renderCurriculumList();
  }

  function renderCurriculumList() {
    const list = $("curriculum-list");
    if (!state.references.length) {
      list.innerHTML = `<p class="muted">No Government or statutory curriculum references uploaded yet.</p>`;
      return;
    }
    list.innerHTML = "";
    state.references.forEach((r) => {
      const card = document.createElement("div");
      card.className = "record-card ref-item";
      const fileInfo = r.file_name
        ? `<span>File: <strong class="mono">${escapeHtml(r.file_name)}</strong> (${Math.max(1, Math.round(r.file_size / 1024))} KB)</span>`
        : `<span class="muted">Metadata record (no file attached)</span>`;

      card.innerHTML = `
        <div>
          <div class="eyebrow">${escapeHtml(r.authority)} &bull; ${escapeHtml(r.academic_year)}</div>
          <strong>${escapeHtml(r.title)}</strong>
          <div class="record-meta">
            <span>Branch: <strong>${escapeHtml(r.branch_code)}</strong></span>
            <span>Sem: <strong>${r.semester_number === 0 ? "All" : r.semester_number}</strong></span>
            <span>Effective: <strong class="mono">${escapeHtml(r.effective_date)}</strong></span>
            <span>Linked Calculations: <strong class="mono">${r.linked_snapshots}</strong></span>
            ${fileInfo}
          </div>
          ${r.notes ? `<p class="muted small" style="margin:6px 0 0">${escapeHtml(r.notes)}</p>` : ""}
        </div>
        <div class="record-actions">
          ${r.stored_filename ? `<a class="btn btn-secondary btn-sm" href="/api/curriculum/${r.id}/download">Download</a>` : ""}
          <button class="btn btn-danger-outline btn-sm" type="button" data-del-ref="${r.id}">Delete</button>
        </div>
      `;
      list.appendChild(card);
    });

    list.querySelectorAll("[data-del-ref]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = Number(e.currentTarget.dataset.delRef);
        await api(`/api/curriculum/${id}`, { method: "DELETE" });
        showToast("Curriculum reference deleted.");
        await loadCurriculumRefs();
      });
    });
  }

  /* ---------------- Timeline & Overview ---------------- */
  async function loadTimeline() {
    if (!state.branches.length) await loadBranches();
    const bId = $("timeline-branch-filter").value;
    const sem = $("timeline-sem-filter").value;
    const params = new URLSearchParams();
    if (bId) params.set("branch_id", bId);
    if (sem) params.set("semester", sem);
    const data = await api(`/api/snapshots?${params.toString()}`);

    const list = $("timeline-list");
    if (!data.snapshots.length) {
      list.innerHTML = `<p class="muted">No saved calculation snapshots yet. Save a calculation inside any Branch &amp; Semester to build your timeline.</p>`;
      return;
    }

    list.innerHTML = "";
    data.snapshots.forEach((s) => {
      const card = document.createElement("div");
      card.className = "record-card";
      card.innerHTML = `
        <div>
          <div class="eyebrow">${escapeHtml(s.effective_date)} &bull; ${escapeHtml(s.timeline_label)}</div>
          <strong>${escapeHtml(s.branch_code)} — ${escapeHtml(s.branch_name)} (Semester ${s.semester_number})</strong>
          <div class="record-meta">
            <span>Students: <strong class="mono">${s.total_students}</strong></span>
            <span>Divisions: <strong class="mono">${s.total_divisions}</strong> (cap ${s.division_capacity})</span>
            <span>Per-Div Hrs: <strong class="mono">${fmt(s.per_div_total_hours)}</strong></span>
            <span>Overall Theory: <strong class="mono">${fmt(s.overall_theory_hours)}</strong></span>
            <span>Overall Lab: <strong class="mono">${fmt(s.overall_lab_hours)}</strong></span>
            <span class="col-emphasis">Grand Overall: <strong class="mono">${fmt(s.overall_total_hours)} hrs/wk</strong></span>
          </div>
          <div class="record-meta">
            <span>Curriculum Ref: <strong>${escapeHtml(s.curriculum_title || "None linked")}</strong></span>
            ${s.revision_note ? `<span>Note: ${escapeHtml(s.revision_note)}</span>` : ""}
          </div>
        </div>
        <div class="record-actions">
          <button class="btn btn-primary btn-sm" type="button" data-load-snap="${s.id}">Open Calculator</button>
          <button class="btn btn-outline btn-sm" type="button" data-exp-snap="${s.id}" data-fmt="xlsx">.xlsx</button>
          <button class="btn btn-outline btn-sm" type="button" data-exp-snap="${s.id}" data-fmt="pdf">.pdf</button>
          <button class="btn btn-danger-outline btn-sm" type="button" data-del-snap="${s.id}">Delete</button>
        </div>
      `;
      list.appendChild(card);
    });

    list.querySelectorAll("[data-load-snap]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = Number(e.currentTarget.dataset.loadSnap);
        const res = await api(`/api/snapshots/${id}`);
        const snap = res.snapshot;
        await openCalculator(snap.branch_id, snap.semester_number);
        applySnapshotToForm(snap);
        showToast(`Loaded snapshot #${id}`);
      });
    });

    list.querySelectorAll("[data-exp-snap]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const id = Number(e.currentTarget.dataset.expSnap);
        const format = e.currentTarget.dataset.fmt;
        downloadExport(format, { snapshot_id: id });
      });
    });

    list.querySelectorAll("[data-del-snap]").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = Number(e.currentTarget.dataset.delSnap);
        await api(`/api/snapshots/${id}`, { method: "DELETE" });
        showToast("Timeline snapshot deleted.");
        await loadTimeline();
      });
    });
  }

  /* ---------------- Faculty Meta Page ---------------- */
  async function loadFacultyMeta() {
    const [bRes, fRes] = await Promise.all([
      state.branches.length ? Promise.resolve({ branches: state.branches }) : api("/api/branches"),
      api("/api/faculty"),
    ]);
    state.branches = bRes.branches;
    state.facultyMembers = fRes.faculty || [];
    renderFacultyMeta();
  }

  function renderFacultyMeta() {
    const grid = $("faculty-dept-grid");
    if (!grid) return;

    const q = ($("faculty-dept-search")?.value || "").trim().toLowerCase();
    const byBranch = new Map();
    state.facultyMembers.forEach((m) => {
      if (!byBranch.has(m.branch_id)) byBranch.set(m.branch_id, []);
      byBranch.get(m.branch_id).push(m);
    });

    const filteredBranches = state.branches.filter((b) => {
      const catOk =
        state.facultyCategory === "ALL" || (b.category || "") === state.facultyCategory;
      if (!catOk) return false;
      if (!q) return true;
      const branchHit =
        b.code.toLowerCase().includes(q) || b.name.toLowerCase().includes(q);
      const staff = byBranch.get(b.id) || [];
      const staffHit = staff.some(
        (m) =>
          m.name.toLowerCase().includes(q) ||
          m.mis_id.toLowerCase().includes(q) ||
          m.designation.toLowerCase().includes(q)
      );
      return branchHit || staffHit;
    });

    if (!filteredBranches.length) {
      grid.innerHTML = `<p class="muted">No departments matched "${escapeHtml(q)}".</p>`;
      return;
    }

    grid.innerHTML = "";
    filteredBranches.forEach((b) => {
      const members = byBranch.get(b.id) || [];
      const totalHours = members.reduce((acc, m) => acc + Number(m.workload_hours || 0), 0);
      const countByDesig = {};
      FACULTY_DESIGNATIONS.forEach((d) => { countByDesig[d] = 0; });
      members.forEach((m) => {
        countByDesig[m.designation] = (countByDesig[m.designation] || 0) + 1;
      });

      const isFormOpen = state.openFacultyForms.has(b.id);
      const isListOpen = state.expandedFacultyDepts.has(b.id);
      const editMember = state.editingFacultyByBranch[b.id] || null;

      const card = document.createElement("article");
      card.className = `faculty-dept-card ${(isListOpen || isFormOpen) ? "is-expanded" : ""}`;
      card.innerHTML = `
        <div class="faculty-dept-head">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              <span class="code-chip">${escapeHtml(b.code)}</span>
              <span class="level-pill">${escapeHtml(b.category || "FET")}</span>
            </div>
            <h3>${escapeHtml(b.name)}</h3>
          </div>
          <div class="faculty-stats-pills">
            <span class="fac-pill">Total Staff: <strong>${members.length}</strong></span>
            <span class="fac-pill">Total Workload: <strong>${fmt(totalHours)} hrs/wk</strong></span>
            <span class="fac-pill">Prof: <strong>${countByDesig["Professor"]}</strong></span>
            <span class="fac-pill">Assoc: <strong>${countByDesig["Associate Professor"]}</strong></span>
            <span class="fac-pill">Asst: <strong>${countByDesig["Assistant Professor"]}</strong></span>
            <span class="fac-pill">Trainer: <strong>${countByDesig["Technical Trainer"]}</strong></span>
            <span class="fac-pill">Lect: <strong>${countByDesig["Lecturer"]}</strong></span>
            <button class="btn btn-outline btn-sm fac-dropdown-btn" type="button" data-toggle-fac-list="${b.id}" aria-expanded="${isListOpen}">
              ${isListOpen ? "&#9652; Hide Faculty" : `&#9662; Show Faculty (${members.length})`}
            </button>
            <label class="btn btn-outline btn-sm file-trigger" title="CSV columns: Designation, Name, MIS ID, Workload Hours, Remarks">
              Import CSV
              <input type="file" accept=".csv,text/csv" data-import-fac-csv="${b.id}" hidden>
            </label>
            <a class="btn btn-outline btn-sm" href="/api/faculty/export/pdf?branch_id=${b.id}" download>Download PDF</a>
            <a class="btn btn-outline btn-sm" href="/api/faculty/export/xlsx?branch_id=${b.id}" download>Download Excel</a>
            <button class="btn btn-primary btn-sm" type="button" data-toggle-fac-form="${b.id}">
              ${isFormOpen ? "Close Form" : "+ Add Faculty"}
            </button>
          </div>
        </div>

        ${isFormOpen ? `
          <form class="faculty-form-box" data-fac-form="${b.id}">
            <div class="eyebrow" style="margin-bottom:8px;">
              ${editMember ? `EDIT FACULTY MEMBER (${escapeHtml(editMember.mis_id)})` : `ADD FACULTY TO ${escapeHtml(b.code)}`}
            </div>
            <div class="faculty-form-grid">
              <label class="field">
                <span>Designation *</span>
                <select name="designation" required>
                  ${FACULTY_DESIGNATIONS.map((d) => `<option value="${d}" ${editMember && editMember.designation === d ? "selected" : ""}>${d}</option>`).join("")}
                </select>
              </label>
              <label class="field">
                <span>Faculty Name *</span>
                <input name="name" type="text" required placeholder="e.g. Dr. Rajesh Patel" value="${escapeHtml(editMember ? editMember.name : "")}">
              </label>
              <label class="field">
                <span>MIS ID *</span>
                <input name="mis_id" type="text" required placeholder="e.g. PUFET1042" value="${escapeHtml(editMember ? editMember.mis_id : "")}">
              </label>
              <label class="field">
                <span>No. of Hours Workload *</span>
                <input name="workload_hours" type="number" min="0" step="0.5" required placeholder="e.g. 16" value="${editMember ? editMember.workload_hours : 16}">
              </label>
              <label class="field">
                <span>Remarks</span>
                <input name="remarks" type="text" placeholder="e.g. Lab Coordinator / Subject Lead" value="${escapeHtml(editMember ? editMember.remarks : "")}">
              </label>
            </div>
            <div class="faculty-form-actions">
              <button class="btn btn-outline btn-sm" type="button" data-cancel-fac-form="${b.id}">Cancel</button>
              <button class="btn btn-primary btn-sm" type="submit">${editMember ? "Update Faculty" : "Save Faculty Member"}</button>
            </div>
          </form>
        ` : ""}

        ${isListOpen ? (members.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Designation</th>
                  <th>Faculty Name</th>
                  <th>MIS ID</th>
                  <th class="num">Workload Hours</th>
                  <th>Remarks</th>
                  <th class="no-print" style="width:130px;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${members.map((m) => `
                  <tr>
                    <td><strong>${escapeHtml(m.designation)}</strong></td>
                    <td>${escapeHtml(m.name)}</td>
                    <td class="mono">${escapeHtml(m.mis_id)}</td>
                    <td class="num col-emphasis">${fmt(m.workload_hours)} hrs</td>
                    <td class="muted">${escapeHtml(m.remarks || "—")}</td>
                    <td class="no-print">
                      <button class="btn btn-outline btn-sm" type="button" data-edit-fac="${m.id}" data-branch-id="${b.id}">Edit</button>
                      <button class="btn btn-danger-outline btn-sm" type="button" data-del-fac="${m.id}">&times;</button>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : `<p class="muted small" style="margin:4px 0 0;">No faculty members added to ${escapeHtml(b.code)} yet.</p>`) : ""}
      `;
      grid.appendChild(card);
    });

    const toggleAllBtn = $("toggle-all-faculty-depts-btn");
    if (toggleAllBtn) {
      const allOpen = filteredBranches.length > 0 && filteredBranches.every((b) => state.expandedFacultyDepts.has(b.id));
      toggleAllBtn.textContent = allOpen ? "Collapse All" : "Expand All";
    }

    grid.querySelectorAll("[data-toggle-fac-list]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const bId = Number(btn.dataset.toggleFacList);
        if (state.expandedFacultyDepts.has(bId)) {
          state.expandedFacultyDepts.delete(bId);
        } else {
          state.expandedFacultyDepts.add(bId);
        }
        renderFacultyMeta();
      });
    });

    grid.querySelectorAll("[data-toggle-fac-form]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const bId = Number(btn.dataset.toggleFacForm);
        if (state.openFacultyForms.has(bId)) {
          state.openFacultyForms.delete(bId);
          state.editingFacultyByBranch[bId] = null;
        } else {
          state.openFacultyForms.add(bId);
        }
        renderFacultyMeta();
      });
    });

    grid.querySelectorAll("[data-cancel-fac-form]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const bId = Number(btn.dataset.cancelFacForm);
        state.openFacultyForms.delete(bId);
        state.editingFacultyByBranch[bId] = null;
        renderFacultyMeta();
      });
    });

    grid.querySelectorAll("[data-fac-form]").forEach((form) => {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const bId = Number(form.dataset.facForm);
        const editObj = state.editingFacultyByBranch[bId] || null;
        const fd = new FormData(form);
        const payload = {
          branch_id: bId,
          designation: fd.get("designation"),
          name: fd.get("name"),
          mis_id: fd.get("mis_id"),
          workload_hours: Number(fd.get("workload_hours") || 0),
          remarks: fd.get("remarks") || "",
        };
        try {
          if (editObj) {
            await api(`/api/faculty/${editObj.id}`, {
              method: "PUT",
              body: JSON.stringify(payload),
            });
            showToast("Faculty member updated.");
          } else {
            await api("/api/faculty", {
              method: "POST",
              body: JSON.stringify(payload),
            });
            showToast("Faculty member added.");
          }
          state.editingFacultyByBranch[bId] = null;
          state.openFacultyForms.delete(bId);
          state.expandedFacultyDepts.add(bId);
          await loadFacultyMeta();
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    grid.querySelectorAll("[data-edit-fac]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const facId = Number(btn.dataset.editFac);
        const bId = Number(btn.dataset.branchId);
        const member = state.facultyMembers.find((m) => m.id === facId);
        if (!member) return;
        state.editingFacultyByBranch[bId] = member;
        state.openFacultyForms.add(bId);
        renderFacultyMeta();
      });
    });

    grid.querySelectorAll("[data-del-fac]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const facId = Number(btn.dataset.delFac);
        await api(`/api/faculty/${facId}`, { method: "DELETE" });
        showToast("Faculty member removed.");
        await loadFacultyMeta();
      });
    });

    grid.querySelectorAll("[data-import-fac-csv]").forEach((input) => {
      input.addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        const bId = Number(input.dataset.importFacCsv);
        if (!file) return;
        try {
          const csvText = await file.text();
          const res = await api("/api/faculty/import-csv", {
            method: "POST",
            body: JSON.stringify({ branch_id: bId, csv_text: csvText }),
          });
          showToast(`Imported ${res.imported_count} faculty member(s) from ${file.name}.`);
          state.expandedFacultyDepts.add(bId);
          await loadFacultyMeta();
        } catch (err) {
          showToast(err.message);
        } finally {
          e.target.value = "";
        }
      });
    });
  }

  function fmtSigned(n) {
    const val = Number(n || 0);
    if (Math.abs(val) < 0.005) return "0";
    return val > 0 ? `+${fmt(val)}` : `-${fmt(Math.abs(val))}`;
  }

  function populateOverviewSemFilter() {
    const sel = $("overview-sem-filter");
    if (!sel) return;
    const sems = state.overviewTerm === "Odd Term" ? [1, 3, 5, 7] : [2, 4, 6, 8];
    const allLabel = state.overviewTerm === "Odd Term" ? "All Odd Semesters" : "All Even Semesters";
    const prev = state.overviewSemFilter;
    sel.innerHTML =
      `<option value="">${allLabel}</option>` +
      sems.map((s) => `<option value="${s}">Semester ${s}</option>`).join("");
    if (sems.map(String).includes(prev)) {
      sel.value = prev;
    } else {
      state.overviewSemFilter = "";
      sel.value = "";
    }
  }

  function parseOverviewQuery(rawQuery) {
    const text = String(rawQuery || "").trim().toLowerCase();
    if (!text) return { deptQuery: "", semQuery: null };

    let semQuery = null;
    // Match explicit "sem 3" / "semester 3" or standalone semester number token (1-12)
    let remainder = text.replace(/\b(?:semester|sem)\s*[-:#]?\s*(\d{1,2})\b/gi, (_, num) => {
      const n = Number(num);
      if (n >= 1 && n <= 12 && semQuery === null) semQuery = n;
      return " ";
    });

    if (semQuery === null) {
      const tokens = remainder.split(/\s+/).filter(Boolean);
      const kept = [];
      tokens.forEach((tok) => {
        if (/^\d{1,2}$/.test(tok)) {
          const n = Number(tok);
          if (n >= 1 && n <= 12 && semQuery === null) {
            semQuery = n;
            return;
          }
        }
        kept.push(tok);
      });
      remainder = kept.join(" ");
    }

    return {
      deptQuery: remainder.replace(/\s+/g, " ").trim(),
      semQuery,
    };
  }

  async function loadOverview() {
    populateOverviewSemFilter();
    const termEncoded = encodeURIComponent(state.overviewTerm);
    const ov = await api(`/api/overview?term=${termEncoded}`);
    state.overviewData = ov;
    renderOverview();
  }

  function renderOverview() {
    const ov = state.overviewData;
    if (!ov) return;

    const termEncoded = encodeURIComponent(state.overviewTerm);
    const termDesc =
      state.overviewTerm === "Odd Term"
        ? "Odd Term semesters (Sem 1, 3, 5, 7)"
        : "Even Term semesters (Sem 2, 4, 6, 8)";

    const { deptQuery, semQuery } = parseOverviewQuery($("overview-search")?.value || "");
    const dropdownSem = state.overviewSemFilter ? Number(state.overviewSemFilter) : null;
    const activeSem = dropdownSem || semQuery;

    if (activeSem && deptQuery) {
      $("overview-term-subtitle").textContent = `Filtered by department "${deptQuery}" and Semester ${activeSem} (${state.overviewTerm}).`;
    } else if (activeSem) {
      $("overview-term-subtitle").textContent = `Filtered by Semester ${activeSem} (${state.overviewTerm}), compared against Faculty Meta work capacity.`;
    } else if (deptQuery) {
      $("overview-term-subtitle").textContent = `Filtered by department "${deptQuery}" in ${termDesc}, compared against Faculty Meta work capacity.`;
    } else {
      $("overview-term-subtitle").textContent = `Grouped by department for ${termDesc}, compared against Faculty Meta work capacity.`;
    }

    const allGroups = ov.department_groups || [];
    const filteredGroups = [];

    allGroups.forEach((g) => {
      const deptMatch =
        !deptQuery ||
        g.branch_code.toLowerCase().includes(deptQuery) ||
        g.branch_name.toLowerCase().includes(deptQuery) ||
        (g.category || "").toLowerCase().includes(deptQuery);
      if (!deptMatch) return;

      const matchedSemesters = activeSem
        ? (g.semesters || []).filter((s) => Number(s.semester_number) === activeSem)
        : (g.semesters || []);

      if (activeSem && !matchedSemesters.length) return;

      const semsToUse = activeSem ? matchedSemesters : (g.semesters || []);
      const deptStudents = semsToUse.reduce((acc, r) => acc + Number(r.total_students || 0), 0);
      const deptDivisions = semsToUse.reduce((acc, r) => acc + Number(r.total_divisions || 0), 0);
      const deptTheory = semsToUse.reduce((acc, r) => acc + Number(r.overall_theory_hours || 0), 0);
      const deptLab = semsToUse.reduce((acc, r) => acc + Number(r.overall_lab_hours || 0), 0);
      const deptTotal = semsToUse.reduce((acc, r) => acc + Number(r.overall_total_hours || 0), 0);
      const capHours = Number(g.faculty_capacity_hours || 0);
      const diffHours = capHours - deptTotal;
      const capStatus = diffHours > 0 ? "Surplus" : (diffHours < 0 ? "Shortage" : "Balanced");
      const semLabels = semsToUse.length
        ? `Sem ${semsToUse.map((r) => r.semester_number).join(", ")}`
        : "No term sems";

      filteredGroups.push({
        ...g,
        semesters: semsToUse,
        semester_labels: semLabels,
        total_students: deptStudents,
        total_divisions: deptDivisions,
        overall_theory_hours: deptTheory,
        overall_lab_hours: deptLab,
        overall_total_hours: deptTotal,
        difference_hours: diffHours,
        capacity_status: capStatus,
      });
    });

    const totalSemCount = filteredGroups.reduce((acc, g) => acc + g.semesters.length, 0);
    const totalStudents = filteredGroups.reduce((acc, g) => acc + g.total_students, 0);
    const totalDivisions = filteredGroups.reduce((acc, g) => acc + g.total_divisions, 0);
    const totalTheory = filteredGroups.reduce((acc, g) => acc + g.overall_theory_hours, 0);
    const totalLab = filteredGroups.reduce((acc, g) => acc + g.overall_lab_hours, 0);
    const totalLoad = filteredGroups.reduce((acc, g) => acc + g.overall_total_hours, 0);
    const totalFacCount = filteredGroups.reduce((acc, g) => acc + Number(g.faculty_count || 0), 0);
    const totalFacCap = filteredGroups.reduce((acc, g) => acc + Number(g.faculty_capacity_hours || 0), 0);
    const grandDiff = totalFacCap - totalLoad;
    const grandStatus = grandDiff > 0 ? "Surplus Capacity" : (grandDiff < 0 ? "Capacity Shortage" : "Balanced");
    const diffClass = grandDiff > 0 ? "diff-pos" : (grandDiff < 0 ? "diff-neg" : "");

    $("overview-kpis").innerHTML = `
      <div class="kpi-box">
        <div class="eyebrow">ACTIVE DEPTS / ${escapeHtml(state.overviewTerm.toUpperCase())} SEMS</div>
        <div class="kpi-value mono">${filteredGroups.length} / ${totalSemCount}</div>
        <div class="muted small">${totalStudents} students &bull; ${totalDivisions} divisions</div>
      </div>
      <div class="kpi-box">
        <div class="eyebrow">FET GRAND WORKLOAD</div>
        <div class="kpi-value mono">${fmt(totalLoad)} <span class="small muted">hrs/wk</span></div>
        <div class="muted small">${fmt(totalTheory)} Th + ${fmt(totalLab)} Lab</div>
      </div>
      <div class="kpi-box">
        <div class="eyebrow">FACULTY META WORK CAPACITY</div>
        <div class="kpi-value mono">${fmt(totalFacCap)} <span class="small muted">hrs/wk</span></div>
        <div class="muted small">${totalFacCount} faculty staff across shown depts</div>
      </div>
      <div class="kpi-box kpi-box-primary">
        <div class="eyebrow">NET BALANCE (CAPACITY &minus; WORKLOAD)</div>
        <div class="kpi-value mono ${diffClass}">${fmtSigned(grandDiff)} <span class="small muted">hrs/wk</span></div>
        <div class="muted small">${grandStatus}</div>
      </div>
    `;

    const deptTbody = $("overview-dept-tbody");
    const deptTfoot = $("overview-dept-tfoot");
    const groupedWrap = $("overview-grouped-depts");

    if (!filteredGroups.length) {
      const emptyMsg = allGroups.length
        ? `No saved ${escapeHtml(state.overviewTerm)} calculations matched your search.`
        : `No saved ${escapeHtml(state.overviewTerm)} calculations or Faculty Meta entries yet.`;
      deptTbody.innerHTML = `<tr><td colspan="11" class="muted" style="text-align:center;padding:24px;">${emptyMsg}</td></tr>`;
      deptTfoot.innerHTML = "";
      groupedWrap.innerHTML = `<p class="muted">${emptyMsg}</p>`;
      return;
    }

    deptTbody.innerHTML = "";
    filteredGroups.forEach((g, idx) => {
      const diff = Number(g.difference_hours || 0);
      const dCls = diff > 0 ? "diff-pos" : (diff < 0 ? "diff-neg" : "");
      const pillCls = diff > 0 ? "diff-surplus" : (diff < 0 ? "diff-shortage" : "diff-balanced");

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="num muted">${idx + 1}</td>
        <td><strong>${escapeHtml(g.branch_code)}</strong> <span class="muted">${escapeHtml(g.branch_name)}</span></td>
        <td class="mono small">${escapeHtml(g.semester_labels)}</td>
        <td class="num">${g.total_students} / ${g.total_divisions}</td>
        <td class="num">${fmt(g.overall_theory_hours)}</td>
        <td class="num">${fmt(g.overall_lab_hours)}</td>
        <td class="num col-emphasis">${fmt(g.overall_total_hours)}</td>
        <td class="num">${g.faculty_count}</td>
        <td class="num">${fmt(g.faculty_capacity_hours)}</td>
        <td class="num ${dCls}">${fmtSigned(diff)} hrs</td>
        <td><span class="diff-pill ${pillCls}">${escapeHtml(g.capacity_status)}</span></td>
      `;
      deptTbody.appendChild(tr);
    });

    const grandPillCls = grandDiff > 0 ? "diff-surplus" : (grandDiff < 0 ? "diff-shortage" : "diff-balanced");
    const grandStatusShort = grandDiff > 0 ? "Surplus" : (grandDiff < 0 ? "Shortage" : "Balanced");
    deptTfoot.innerHTML = `
      <tr>
        <td></td>
        <td><strong>FET GRAND TOTAL</strong></td>
        <td class="mono small">${totalSemCount} Sem(s)</td>
        <td class="num">${totalStudents} / ${totalDivisions}</td>
        <td class="num">${fmt(totalTheory)}</td>
        <td class="num">${fmt(totalLab)}</td>
        <td class="num col-emphasis">${fmt(totalLoad)}</td>
        <td class="num">${totalFacCount}</td>
        <td class="num">${fmt(totalFacCap)}</td>
        <td class="num ${diffClass}">${fmtSigned(grandDiff)} hrs</td>
        <td><span class="diff-pill ${grandPillCls}">${grandStatusShort}</span></td>
      </tr>
    `;

    groupedWrap.innerHTML = "";
    filteredGroups.forEach((g) => {
      const diff = Number(g.difference_hours || 0);
      const pillCls = diff > 0 ? "diff-surplus" : (diff < 0 ? "diff-shortage" : "diff-balanced");
      const pdfUrl = `/api/overview/department/export/pdf?branch_id=${g.branch_id}&term=${termEncoded}`;
      const xlsxUrl = `/api/overview/department/export/xlsx?branch_id=${g.branch_id}&term=${termEncoded}`;
      const card = document.createElement("article");
      card.className = "overview-group-card";
      card.innerHTML = `
        <div class="overview-group-head">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              <span class="code-chip">${escapeHtml(g.branch_code)}</span>
              <span class="level-pill">${escapeHtml(g.semester_labels)}</span>
            </div>
            <h4>${escapeHtml(g.branch_name)}</h4>
          </div>
          <div class="faculty-stats-pills">
            <span class="fac-pill">Grand Workload: <strong>${fmt(g.overall_total_hours)} hrs/wk</strong></span>
            <span class="fac-pill">Work Capacity (${g.faculty_count}): <strong>${fmt(g.faculty_capacity_hours)} hrs/wk</strong></span>
            <span class="diff-pill ${pillCls}">${fmtSigned(diff)} hrs (${escapeHtml(g.capacity_status)})</span>
            <a class="btn btn-secondary btn-sm" href="${pdfUrl}" download>Download PDF</a>
            <a class="btn btn-secondary btn-sm" href="${xlsxUrl}" download>Download Excel</a>
          </div>
        </div>
        ${g.semesters.length ? `
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th class="num">Sem</th>
                  <th>Timeline</th>
                  <th>Curriculum Ref</th>
                  <th class="num">Students</th>
                  <th class="num">Divisions</th>
                  <th class="num">Per-Div Hrs</th>
                  <th class="num">Overall Theory</th>
                  <th class="num">Overall Lab</th>
                  <th class="num col-emphasis">Overall Hrs/Wk</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                ${g.semesters.map((r) => `
                  <tr>
                    <td class="num"><strong>Sem ${r.semester_number}</strong></td>
                    <td>${escapeHtml(r.timeline_label)}</td>
                    <td>${escapeHtml(r.curriculum_title || "—")}</td>
                    <td class="num">${r.total_students}</td>
                    <td class="num">${r.total_divisions}</td>
                    <td class="num">${fmt(r.per_div_total_hours)}</td>
                    <td class="num">${fmt(r.overall_theory_hours)}</td>
                    <td class="num">${fmt(r.overall_lab_hours)}</td>
                    <td class="num col-emphasis">${fmt(r.overall_total_hours)}</td>
                    <td><button class="btn btn-outline btn-sm" type="button" data-jump-branch="${r.branch_id}" data-jump-sem="${r.semester_number}">Open</button></td>
                  </tr>
                `).join("")}
              </tbody>
              <tfoot>
                <tr>
                  <td colspan="3"><strong>${escapeHtml(g.branch_code)} ${escapeHtml(state.overviewTerm)} Subtotal</strong></td>
                  <td class="num">${g.total_students}</td>
                  <td class="num">${g.total_divisions}</td>
                  <td class="num muted">—</td>
                  <td class="num">${fmt(g.overall_theory_hours)}</td>
                  <td class="num">${fmt(g.overall_lab_hours)}</td>
                  <td class="num col-emphasis">${fmt(g.overall_total_hours)}</td>
                  <td></td>
                </tr>
              </tfoot>
            </table>
          </div>
        ` : `<p class="muted small" style="margin:4px 0 0;">No saved ${escapeHtml(state.overviewTerm)} semesters for ${escapeHtml(g.branch_code)} yet (Faculty Capacity: ${fmt(g.faculty_capacity_hours)} hrs/wk).</p>`}
      `;
      groupedWrap.appendChild(card);
    });

    groupedWrap.querySelectorAll("[data-jump-branch]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const bId = Number(e.currentTarget.dataset.jumpBranch);
        const sem = Number(e.currentTarget.dataset.jumpSem);
        openCalculator(bId, sem);
      });
    });
  }

  /* ---------------- Exports & Clipboard ---------------- */
  function buildCurrentPayload() {
    return {
      branch_id: state.selectedBranchId,
      semester_number: state.selectedSemester,
      total_students: Number($("total-students").value || 0),
      division_capacity: Number($("division-capacity").value || 1),
      min_new_division_students: Number($("min-new-div").value || 0),
      timeline_label: $("timeline-label").value.trim(),
      effective_date: $("effective-date").value,
      revision_note: $("revision-note").value.trim(),
      curriculum_ref_id: $("curriculum-ref-select").value ? Number($("curriculum-ref-select").value) : null,
      subjects: state.subjects.filter((s) => s.subject_name && s.subject_name.trim()),
    };
  }

  async function downloadExport(format, customPayload = null) {
    try {
      const payload = customPayload || buildCurrentPayload();
      if (!customPayload && !payload.subjects.length) {
        showToast("Add at least one subject with a name before exporting.");
        return;
      }
      const res = await fetch(`/api/export/${format}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.error || "Export failed");
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition") || "";
      const m = cd.match(/filename="([^"]+)"/);
      const filename = m ? m[1] : `Hayagriva_Workload.${format}`;

      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast(`Exported ${filename}`);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function copyForGoogleSheets() {
    const calc = computeLiveWorkload();
    const branch = state.branches.find((b) => b.id === state.selectedBranchId);
    const lines = [
      ["Parul University — FET", "Parul's Hayagriva", `${branch ? branch.code : "FET"} - Sem ${state.selectedSemester}`].join("\t"),
      ["Students", state.totalStudents, "Capacity/Div", state.divisionCapacity, "Total Divisions", calc.totalDivisions].join("\t"),
      ["S.No", "Code", "Subject Name", "Theory Credits", "Lab Credits", "Lab Batches/Div", "Theory Hrs (1 Div)", "Lab Hrs (1 Div)", "Indiv Total (1 Div)", "Overall Theory", "Overall Lab", "Overall Total"].join("\t"),
    ];
    calc.rows.forEach((r) => {
      lines.push([
        r.sno,
        r.subject_code,
        r.subject_name,
        fmt(r.theory_credits),
        fmt(r.lab_credits),
        r.lab_batches,
        fmt(r.theory_hours_per_div),
        fmt(r.lab_hours_per_div),
        fmt(r.total_hours_per_div),
        fmt(r.overall_theory_hours),
        fmt(r.overall_lab_hours),
        fmt(r.overall_total_hours),
      ].join("\t"));
    });
    const t = calc.totals;
    lines.push([
      "", "", "GRAND TOTAL (PER WEEK)",
      fmt(t.theoryCredits), fmt(t.labCredits), "-",
      fmt(t.perDivTheory), fmt(t.perDivLab), fmt(t.perDivTotal),
      fmt(t.overallTheory), fmt(t.overallLab), fmt(t.overallTotal),
    ].join("\t"));

    await navigator.clipboard.writeText(lines.join("\n"));
    showToast("Copied table (TSV) — paste directly into Google Sheets!");
  }

  /* ---------------- Event Wiring ---------------- */
  function wireEvents() {
    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.nav));
    });

    $("home-brand-link").addEventListener("click", () => navigateTo("branches"));

    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => navigateTo(btn.dataset.jump));
    });

    // Backtrack buttons across all sub-pages
    $("sem-page-back-btn").addEventListener("click", goBack);
    $("sem-page-home-btn").addEventListener("click", () => navigateTo("branches"));
    $("calc-back-btn").addEventListener("click", goBack);
    $("calc-back-sems-btn").addEventListener("click", () => openBranchSemesters(state.selectedBranchId));
    $("calc-back-branches-btn").addEventListener("click", () => navigateTo("branches"));
    $("calc-crumb-branch-btn").addEventListener("click", () => openBranchSemesters(state.selectedBranchId));
    $("tl-back-btn").addEventListener("click", goBack);
    $("curr-back-btn").addEventListener("click", goBack);
    $("fac-back-btn").addEventListener("click", goBack);
    $("ov-back-btn").addEventListener("click", goBack);

    $("quick-sem-select").addEventListener("change", (e) => {
      openCalculator(state.selectedBranchId, Number(e.target.value));
    });

    $("branch-search").addEventListener("input", renderBranchGrid);

    document.querySelectorAll("#branch-category-tabs .cat-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        state.selectedCategory = tab.dataset.cat;
        document.querySelectorAll("#branch-category-tabs .cat-tab").forEach((t) => {
          t.classList.toggle("active", t === tab);
        });
        renderBranchGrid();
      });
    });

    $("faculty-dept-search").addEventListener("input", renderFacultyMeta);

    $("toggle-all-faculty-depts-btn")?.addEventListener("click", () => {
      const visibleBranches = state.branches.filter(
        (b) => state.facultyCategory === "ALL" || (b.category || "") === state.facultyCategory
      );
      const allOpen = visibleBranches.length > 0 && visibleBranches.every((b) => state.expandedFacultyDepts.has(b.id));
      if (allOpen) {
        visibleBranches.forEach((b) => state.expandedFacultyDepts.delete(b.id));
      } else {
        visibleBranches.forEach((b) => state.expandedFacultyDepts.add(b.id));
      }
      renderFacultyMeta();
    });

    $("download-faculty-csv-template-btn")?.addEventListener("click", () => {
      const sampleCsv = [
        "Designation,Name,MIS ID,Workload Hours,Remarks",
        "Professor,Dr. Rajesh Patel,PUFET1001,12,HOD / Theory & Project Guide",
        "Associate Professor,Dr. Neha Desai,PUFET1002,16,Semester Coordinator",
        "Assistant Professor,Prof. Rohan Verma,PUFET1003,18,DSA Theory & Lab",
        "Technical Trainer,Mr. Suresh Joshi,PUFET1004,22,Programming & Cloud Lab",
        "Lecturer,Mr. Vivek Rao,PUFET1005,20,Core Tutorial & Lab",
      ].join("\n");
      const blob = new Blob(["\ufeff" + sampleCsv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "Hayagriva_Faculty_Meta_Template.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast("Downloaded Hayagriva_Faculty_Meta_Template.csv");
    });

    document.querySelectorAll("#faculty-category-tabs .fac-cat-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        state.facultyCategory = tab.dataset.facCat;
        document.querySelectorAll("#faculty-category-tabs .fac-cat-tab").forEach((t) => {
          t.classList.toggle("active", t === tab);
        });
        renderFacultyMeta();
      });
    });

    document.querySelectorAll(".term-toggle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.overviewTerm = btn.dataset.ovTerm;
        state.overviewSemFilter = "";
        document.querySelectorAll(".term-toggle-btn").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        loadOverview();
      });
    });

    $("overview-search")?.addEventListener("input", renderOverview);
    $("overview-sem-filter")?.addEventListener("change", (e) => {
      state.overviewSemFilter = e.target.value;
      renderOverview();
    });

    $("total-students").addEventListener("input", (e) => {
      state.totalStudents = Number(e.target.value || 0);
      markUnsaved();
      renderCalculationOutputs();
    });

    $("division-capacity").addEventListener("input", (e) => {
      state.divisionCapacity = Math.max(1, Number(e.target.value || 1));
      markUnsaved();
      renderCalculationOutputs();
    });

    $("min-new-div").addEventListener("input", (e) => {
      state.minNewDiv = Math.max(0, Number(e.target.value || 0));
      markUnsaved();
      renderCalculationOutputs();
    });

    ["timeline-label", "effective-date", "curriculum-ref-select", "revision-note"].forEach((id) => {
      $(id).addEventListener("change", () => {
        state.timelineLabel = $("timeline-label").value;
        state.effectiveDate = $("effective-date").value;
        state.curriculumRefId = $("curriculum-ref-select").value;
        state.revisionNote = $("revision-note").value;
        markUnsaved();
      });
    });

    $("add-subject-btn").addEventListener("click", () => {
      state.subjects.push({
        subject_code: "",
        subject_name: "",
        theory_credits: 3,
        lab_credits: 1,
        lab_batches: 2,
      });
      markUnsaved();
      renderSubjectsTable();
    });

    $("load-sample-btn").addEventListener("click", () => {
      state.subjects = structuredClone(SAMPLE_SUBJECTS);
      markUnsaved();
      renderSubjectsTable();
      showToast("Loaded 5-subject CSV sample.");
    });

    $("csv-import-input").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const csvText = await file.text();
        const res = await api("/api/import-csv", {
          method: "POST",
          body: JSON.stringify({ csv_text: csvText }),
        });
        state.subjects = res.subjects;
        markUnsaved();
        renderSubjectsTable();
        showToast(`Imported ${res.subjects.length} subjects from ${file.name}`);
      } catch (err) {
        showToast(err.message);
      } finally {
        e.target.value = "";
      }
    });

    $("save-snapshot-btn").addEventListener("click", async () => {
      try {
        const payload = buildCurrentPayload();
        if (!payload.subjects.length) {
          showToast("Please add at least one subject with a name.");
          return;
        }
        const isUpdate = Boolean(state.loadedSnapshotId);
        const url = isUpdate ? `/api/snapshots/${state.loadedSnapshotId}` : "/api/snapshots";
        const method = isUpdate ? "PUT" : "POST";
        const res = await api(url, {
          method,
          body: JSON.stringify(payload),
        });
        markSaved(res.snapshot);
        showToast(
          isUpdate
            ? `Updated existing calculation (Snapshot #${res.snapshot.id})`
            : `Saved to timeline (Snapshot #${res.snapshot.id})`
        );
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("export-xlsx-btn").addEventListener("click", () => downloadExport("xlsx"));
    $("export-pdf-btn").addEventListener("click", () => downloadExport("pdf"));
    $("export-csv-btn").addEventListener("click", () => downloadExport("csv"));
    $("print-pdf-btn").addEventListener("click", () => {
      $("print-timestamp").textContent = `Generated: ${new Date().toLocaleString()}`;
      window.print();
    });
    $("copy-sheets-btn").addEventListener("click", copyForGoogleSheets);

    $("quick-upload-ref-btn").addEventListener("click", () => navigateTo("curriculum"));

    // Curriculum Upload Form
    $("curriculum-upload-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const file = $("ref-file").files?.[0];
        let b64 = "";
        if (file) {
          b64 = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
              const resStr = String(reader.result || "");
              const comma = resStr.indexOf(",");
              resolve(comma >= 0 ? resStr.slice(comma + 1) : resStr);
            };
            reader.onerror = () => reject(new Error("Failed to read selected file."));
            reader.readAsDataURL(file);
          });
        }

        const res = await api("/api/curriculum", {
          method: "POST",
          body: JSON.stringify({
            title: $("ref-title").value,
            authority: $("ref-authority").value,
            academic_year: $("ref-ay").value,
            effective_date: $("ref-date").value,
            branch_code: $("ref-branch").value,
            semester_number: Number($("ref-semester").value || 0),
            notes: $("ref-notes").value,
            file_name: file ? file.name : "",
            mime_type: file ? file.type || "application/octet-stream" : "",
            content_base64: b64,
          }),
        });
        e.target.reset();
        $("ref-authority").value = "AICTE";
        $("ref-ay").value = "2026-27";
        $("ref-date").value = new Date().toISOString().slice(0, 10);
        await loadCurriculumRefs();
        state.curriculumRefId = String(res.reference.id);
        $("curriculum-ref-select").value = state.curriculumRefId;
        showToast("Curriculum reference saved.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // Add / Delete Branch
    $("open-add-branch-btn").addEventListener("click", () => $("branch-modal").classList.remove("hidden"));
    $("close-branch-modal").addEventListener("click", () => $("branch-modal").classList.add("hidden"));
    $("cancel-branch-modal").addEventListener("click", () => $("branch-modal").classList.add("hidden"));

    $("add-branch-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/branches", {
          method: "POST",
          body: JSON.stringify({
            code: $("new-branch-code").value,
            name: $("new-branch-name").value,
            programme_level: $("new-branch-level").value,
            category: $("new-branch-category").value,
            total_semesters: Number($("new-branch-sems").value || 8),
            description: $("new-branch-desc").value,
          }),
        });
        $("branch-modal").classList.add("hidden");
        e.target.reset();
        await loadBranches();
        await openBranchSemesters(res.branch.id);
        showToast(`Branch ${res.branch.code} added.`);
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("delete-branch-btn").addEventListener("click", async () => {
      if (!state.selectedBranchId) return;
      try {
        await api(`/api/branches/${state.selectedBranchId}`, { method: "DELETE" });
        state.selectedBranchId = null;
        showToast("Custom branch deleted.");
        navigateTo("branches", { recordHistory: false });
      } catch (err) {
        showToast(err.message, true);
      }
    });

    $("refresh-timeline-btn").addEventListener("click", loadTimeline);
    $("timeline-branch-filter").addEventListener("change", loadTimeline);
    $("timeline-sem-filter").addEventListener("change", loadTimeline);
    $("refresh-overview-btn").addEventListener("click", loadOverview);

    $("agent-status-pill").addEventListener("click", async () => {
      const info = await api("/api/agent/status");
      showToast(info.message);
    });
  }

  const CAMPUS_PHOTO_QUEUE = [
    "/assets/pu-fet-entrance.jpg",
    "/assets/pu-lab.jpg",
    "/assets/pu-panorama.jpg",
    "/assets/pu-gate.jpg",
    "/assets/pu-brick.jpg",
    "/assets/pu-campus.jpg",
    "/assets/pu-bhagat.jpg",
    "/assets/pu-garden.jpg",
    "/assets/pu-wepu.jpg",
    "/assets/pu-sunset.jpg",
    "/assets/pu-grounds.jpg",
  ];

  function initCampusQueue() {
    const img0 = $("hero-photo-0");
    const img1 = $("hero-photo-1");
    const dotsWrap = $("gallery-dots");
    const gallery = $("hero-gallery");
    if (!img0 || !img1 || !dotsWrap) return;

    let head = 0;
    let paused = false;

    dotsWrap.innerHTML = CAMPUS_PHOTO_QUEUE.map(
      (_, idx) => `<span class="gallery-dot ${idx === 0 ? "active" : ""}"></span>`
    ).join("");
    const dots = Array.from(dotsWrap.querySelectorAll(".gallery-dot"));

    function renderPair(animate = true) {
      const first = CAMPUS_PHOTO_QUEUE[head % CAMPUS_PHOTO_QUEUE.length];
      const second = CAMPUS_PHOTO_QUEUE[(head + 1) % CAMPUS_PHOTO_QUEUE.length];
      if (animate) {
        img0.classList.add("is-fading");
        img1.classList.add("is-fading");
        setTimeout(() => {
          img0.src = first;
          img1.src = second;
          img0.classList.remove("is-fading");
          img1.classList.remove("is-fading");
        }, 180);
      } else {
        img0.src = first;
        img1.src = second;
      }
      dots.forEach((d, idx) => d.classList.toggle("active", idx === head));
    }

    function step(delta) {
      const n = CAMPUS_PHOTO_QUEUE.length;
      head = (head + delta + n) % n;
      renderPair(true);
    }

    $("gallery-prev-btn")?.addEventListener("click", () => step(-1));
    $("gallery-next-btn")?.addEventListener("click", () => step(1));
    gallery?.addEventListener("mouseenter", () => { paused = true; });
    gallery?.addEventListener("mouseleave", () => { paused = false; });

    renderPair(false);
    setInterval(() => {
      if (!paused && state.activePage === "branches") {
        step(1);
      }
    }, 3800);
  }

  async function bootstrap() {
    wireEvents();
    initCampusQueue();
    $("effective-date").value = state.effectiveDate;
    $("ref-date").value = state.effectiveDate;
    syncFormInputs();
    renderSubjectsTable();
    await Promise.all([loadBranches(), loadCurriculumRefs()]);
  }

  bootstrap().catch((err) => {
    console.error(err);
    showToast(`Initialization error: ${err.message}`);
  });
})();
