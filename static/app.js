/* ==========================================================================
   MeetNote — local meeting notes organiser (frontend, no build step)
   ========================================================================== */
const state = {
  mode: "paste",
  files: [],
  audio: null,
  current: null,        // structured meeting data object
  currentId: null,      // saved meeting id (if reused)
  model: "",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];

/* ---------- Toast ---------- */
let toastTimer;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast show" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.className = "toast"), 3200);
}

/* ---------- View tabs ---------- */
$$(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    // Navigation links (e.g. Task Delay Analyzer) should not be treated as view tabs.
    if (tab.classList.contains("link-tab") || !tab.dataset.view) return;
    $$(".tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    const view = tab.dataset.view;
    $$(".view").forEach((v) => v.classList.remove("active"));
    $(`#view-${view}`).classList.add("active");
    if (view === "history") loadHistory();
  });
});

/* ---------- Input mode segments ---------- */
$$(".seg").forEach((seg) => {
  seg.addEventListener("click", () => {
    $$(".seg").forEach((s) => s.classList.remove("active"));
    seg.classList.add("active");
    const mode = seg.dataset.mode;
    state.mode = mode;
    $$(".pane").forEach((p) => p.classList.remove("active"));
    $(`#pane-${mode}`).classList.add("active");
  });
});

/* ---------- File handling ---------- */
function renderFileList(containerId, files, kind) {
  const el = $(containerId);
  el.innerHTML = "";
  files.forEach((f, i) => {
    const chip = document.createElement("div");
    chip.className = "file-chip";
    chip.innerHTML = `<span>📄 ${f.name}</span>`;
    const btn = document.createElement("button");
    btn.textContent = "×";
    btn.addEventListener("click", () => {
      if (kind === "audio") {
        state.audio = null;
        $("#audio-input").value = "";
      } else {
        state.files.splice(i, 1);
      }
      renderFileList(containerId, kind === "audio" ? [] : state.files, kind);
    });
    chip.appendChild(btn);
    el.appendChild(chip);
  });
}

function setupDropzone(dropzoneId, inputId, kind) {
  const dz = $(dropzoneId);
  const input = $(inputId);
  dz.addEventListener("click", () => input.click());
  input.addEventListener("change", () => acceptFiles([...input.files], kind));
  ["dragover", "dragenter"].forEach((ev) =>
    dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("dragover"); })
  );
  ["dragleave", "drop"].forEach((ev) =>
    dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("dragover"); })
  );
  dz.addEventListener("drop", (e) => acceptFiles([...e.dataTransfer.files], kind));
}

function acceptFiles(files, kind) {
  if (kind === "audio") {
    state.audio = files[0] || null;
    renderFileList("#audio-list", state.audio ? [state.audio] : [], "audio");
  } else {
    state.files = files;
    renderFileList("#file-list", state.files, "files");
  }
}

setupDropzone("#dropzone-files", "#file-input", "files");
setupDropzone("#dropzone-audio", "#audio-input", "audio");

/* ---------- Health & models ---------- */
async function checkHealth() {
  try {
    const r = await fetch("/api/health");
    const data = await r.json();
    const statusEl = $("#status");
    if (data.ollama_available) {
      statusEl.className = "status online";
      $("#status-text").textContent = `Local AI ready${data.models.length ? " (" + data.models.length + " models)" : ""}`;
      const sel = $("#model-select");
      sel.innerHTML = '<option value="">Auto (first available)</option>';
      data.models.forEach((m) => {
        const o = document.createElement("option");
        o.value = m; o.textContent = m;
        sel.appendChild(o);
      });
    } else {
      statusEl.className = "status offline";
      $("#status-text").textContent = "Ollama offline — fallback active";
      $("#setup-banner").classList.remove("hidden");
    }
  } catch {
    $("#status").className = "status offline";
    $("#status-text").textContent = "Backend unreachable";
    $("#setup-banner").classList.remove("hidden");
  }
}
$("#model-select").addEventListener("change", (e) => (state.model = e.target.value));
$("#banner-close").addEventListener("click", () => $("#setup-banner").classList.add("hidden"));

/* ---------- Organise ---------- */
async function getText() {
  if (state.mode === "paste") {
    const t = $("#notes").value.trim();
    if (!t) throw new Error("Paste some notes first.");
    return t;
  }
  if (state.mode === "files") {
    if (!state.files.length) throw new Error("Upload at least one file first.");
    const fd = new FormData();
    state.files.forEach((f) => fd.append("files", f));
    const r = await fetch("/api/extract", { method: "POST", body: fd });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Could not read files.");
    return data.text;
  }
  if (state.mode === "audio") {
    if (!state.audio) throw new Error("Add an audio file first.");
    toast("Transcribing audio locally — this can take a while…");
    const fd = new FormData();
    fd.append("file", state.audio);
    fd.append("model_size", $("#whisper-model").value);
    const r = await fetch("/api/transcribe", { method: "POST", body: fd });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Transcription failed.");
    $("#notes").value = data.text;
    return data.text;
  }
}

function setBusy(btn, busy) {
  const label = btn.querySelector(".btn-label");
  const sp = btn.querySelector(".spinner");
  btn.disabled = busy;
  if (sp) sp.classList.toggle("hidden", !busy);
  if (label) label.style.opacity = busy ? ".6" : "1";
}

$("#organise-btn").addEventListener("click", async () => {
  const btn = $("#organise-btn");
  try {
    setBusy(btn, true);
    $("#compose-output").textContent = "";
    $("#compose-output").classList.remove("compose-success", "compose-error");
    const text = await getText();
    const body = {
      text,
      meeting_type: $("#meeting-type").value,
      model_name: state.model || null,
    };
    const r = await fetch("/api/organise", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Organising failed.");
    state.current = data;
    state.currentId = null;
    fillEditor(data);

    const out = $("#compose-output");
    if (data._engine === "ollama") {
      out.textContent = `Structured with local AI model: ${data._model}.`;
      out.classList.add("compose-success");
      toast("Notes organised with local AI.");
    } else {
      const reason = data._error ? `Reason: ${data._error}` : "Reason: Local AI (Ollama) is not available or no model is installed.";
      out.textContent =
        "Local AI was NOT used, so the result came from the built-in basic parser (this is why it may look generic/incomplete). " +
        reason +
        ' Fix: start Ollama, run "ollama pull llama3.1" (or install a model you have), select the model, then click Organise again.';
      out.classList.add("compose-error");
      toast("Local AI was not used - showing basic fallback result.", true);
    }
  } catch (e) {
    const out = $("#compose-output");
    out.textContent = e.message;
    out.classList.add("compose-error");
    toast(e.message, true);
  } finally {
    setBusy(btn, false);
  }
});

/* ---------- Editor ---------- */
function fillEditor(d) {
  $("#editor").classList.add("hidden");
  $("#editor").style.display = "none";
  $("#editor-fields").classList.remove("hidden");

  $("#f-title").value = d.title || "";
  $("#f-date").value = d.date || "";
  $("#f-attendees").value = (d.attendees || []).join(", ");
  $("#f-summary").value = d.summary || "";
  $("#f-keypoints").value = (d.key_points || []).join("\n");
  $("#f-decisions").value = (d.decisions || []).join("\n");
  $("#f-open").value = (d.open_questions || []).join("\n");
  $("#f-next").value = (d.next_steps || []).join("\n");
  renderActions(d.action_items || []);
}

function renderActions(items) {
  const list = $("#actions-list");
  list.innerHTML = "";
  items.forEach((it) => addActionRow(it));
  if (!items.length) addActionRow({});
}

function addActionRow(item = {}) {
  const row = document.createElement("div");
  row.className = "action-row";
  row.innerHTML = `
    <input class="a-task" placeholder="Task" value="${escapeAttr(item.task || "")}" />
    <input class="a-owner" placeholder="Owner" value="${escapeAttr(item.owner || "")}" />
    <input class="a-due" placeholder="Due" value="${escapeAttr(item.due_date || "")}" />
    <button class="del" title="Remove">×</button>`;
  row.querySelector(".del").addEventListener("click", () => row.remove());
  $("#actions-list").appendChild(row);
}

$("#add-action").addEventListener("click", () => addActionRow({}));

function escapeAttr(s) {
  return String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}
function lines(val) {
  return val.split("\n").map((s) => s.trim()).filter(Boolean);
}
function collectMeeting() {
  const actions = [...$$("#actions-list .action-row")]
    .map((row) => ({
      task: row.querySelector(".a-task").value.trim(),
      owner: row.querySelector(".a-owner").value.trim() || "Unassigned",
      due_date: row.querySelector(".a-due").value.trim() || "TBD",
    }))
    .filter((a) => a.task);

  return {
    title: $("#f-title").value.trim() || "Meeting Notes",
    date: $("#f-date").value.trim(),
    attendees: $("#f-attendees").value.split(",").map((s) => s.trim()).filter(Boolean),
    summary: $("#f-summary").value.trim(),
    key_points: lines($("#f-keypoints").value),
    decisions: lines($("#f-decisions").value),
    action_items: actions,
    open_questions: lines($("#f-open").value),
    next_steps: lines($("#f-next").value),
  };
}

/* ---------- PDF ---------- */
$("#download-btn").addEventListener("click", async () => {
  const btn = $("#download-btn");
  try {
    setBusy(btn, true);
    const meeting_data = collectMeeting();
    const r = await fetch("/api/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ meeting_data }),
    });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      throw new Error(d.detail || "PDF export failed.");
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const safe = meeting_data.title.replace(/[^a-z0-9]+/gi, "_");
    a.download = `${safe || "meeting-notes"}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast("PDF downloaded ✓");
  } catch (e) {
    toast(e.message, true);
  } finally {
    setBusy(btn, false);
  }
});

/* ---------- Save ---------- */
$("#save-btn").addEventListener("click", async () => {
  try {
    const meeting_data = collectMeeting();
    const r = await fetch("/api/meetings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        meeting_data,
        raw_input: $("#notes").value,
        meeting_type: $("#meeting-type").value,
      }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || "Save failed.");
    state.currentId = data.id;
    toast("Saved to history ✓");
  } catch (e) {
    toast(e.message, true);
  }
});

$("#reset-btn").addEventListener("click", () => {
  state.current = null;
  state.currentId = null;
  state.files = [];
  state.audio = null;
  $("#notes").value = "";
  $("#file-list").innerHTML = "";
  $("#audio-list").innerHTML = "";
  $("#compose-output").textContent = "";
  $("#editor-fields").classList.add("hidden");
  $("#editor").classList.remove("hidden");
  $("#editor").style.display = "";
});

/* ---------- History ---------- */
async function loadHistory() {
  const list = $("#history-list");
  list.innerHTML = '<div class="empty-state"><p>Loading…</p></div>';
  try {
    const r = await fetch("/api/meetings");
    const data = await r.json();
    const meetings = data.meetings || [];
    $("#history-count").textContent = meetings.length ? `${meetings.length} saved` : "";
    if (!meetings.length) {
      list.innerHTML = '<div class="empty-state"><span class="es-icon">🗂</span><p>No meetings saved yet.</p></div>';
      return;
    }
    list.innerHTML = "";
    meetings.forEach((m) => {
      const item = document.createElement("div");
      item.className = "history-item";
      item.innerHTML = `
        <div class="hi-main">
          <h3>${escapeHtml(m.title)}</h3>
          <p>${escapeHtml(m.date || "")} · ${escapeHtml(m.attendees || "")}</p>
        </div>
        <div class="hi-actions">
          <button class="btn ghost tiny open-btn">Open</button>
          <button class="btn ghost tiny pdf-btn">PDF</button>
          <button class="btn ghost tiny del-btn">Delete</button>
        </div>`;
      item.querySelector(".open-btn").addEventListener("click", () => openMeeting(m.id));
      item.querySelector(".pdf-btn").addEventListener("click", () => downloadSaved(m.id));
      item.querySelector(".del-btn").addEventListener("click", () => deleteMeeting(m.id));
      list.appendChild(item);
    });
  } catch {
    list.innerHTML = '<div class="empty-state"><p>Could not load history.</p></div>';
  }
}

async function openMeeting(id) {
  try {
    const r = await fetch(`/api/meetings/${id}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail);
    state.current = data.structured_data;
    state.currentId = id;
    fillEditor(data.structured_data);
    $("#notes").value = data.raw_input || "";
    document.querySelector('.tab[data-view="compose"]').click();
    toast("Meeting loaded");
  } catch (e) {
    toast(e.message || "Could not open meeting.", true);
  }
}

async function downloadSaved(id) {
  try {
    const r = await fetch(`/api/meetings/${id}`);
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail);
    const meeting_data = data.structured_data;
    const pr = await fetch("/api/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ meeting_data }),
    });
    if (!pr.ok) throw new Error("PDF failed.");
    const blob = await pr.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(meeting_data.title || "meeting").replace(/[^a-z0-9]+/gi, "_")}.pdf`;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
    toast("PDF downloaded ✓");
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteMeeting(id) {
  if (!confirm("Delete this meeting from history?")) return;
  try {
    const r = await fetch(`/api/meetings/${id}`, { method: "DELETE" });
    if (!r.ok) throw new Error("Delete failed.");
    toast("Deleted");
    loadHistory();
  } catch (e) {
    toast(e.message, true);
  }
}

function escapeHtml(s) {
  return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

/* ---------- Init ---------- */
checkHealth();
