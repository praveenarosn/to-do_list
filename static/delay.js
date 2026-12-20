(() => {
  const fileEl = document.getElementById('file');
  const sheetEl = document.getElementById('sheet');
  const testSizeEl = document.getElementById('testSize');
  const runBtn = document.getElementById('runBtn');
  const statusline = document.getElementById('statusline');
  const results = document.getElementById('results');

  function setStatus(msg, isError = false) {
    statusline.textContent = msg;
    statusline.className = 'statusline' + (isError ? ' error' : '');
  }

  function pct(x) {
    if (x === null || x === undefined || Number.isNaN(x)) return 'n/a';
    return (x * 100).toFixed(1) + '%';
  }
  function num(x, d = 3) {
    if (x === null || x === undefined || Number.isNaN(x)) return 'n/a';
    return Number(x).toFixed(d);
  }
  function esc(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function renderOverview(ov) {
    const cards = [
      { k: 'Raw rows', v: ov.raw_rows, s: 'from uploaded file' },
      { k: 'Rows used', v: ov.rows_after_cleaning, s: `label match ${ov.label_match_rate == null ? 'n/a' : pct(ov.label_match_rate)}` },
      { k: 'Train / Test', v: `${ov.train_size} / ${ov.test_size}`, s: 'time-based split' },
      { k: 'Train delay rate', v: pct(ov.train_delay_rate), s: 'is_delayed = 1' },
      { k: 'Test delay rate', v: pct(ov.test_delay_rate), s: 'holdout period' },
      { k: 'Comparable labels', v: ov.comparable_label_rows, s: 'rows with valid dates' },
    ];
    document.getElementById('overviewCards').innerHTML = cards.map(c => `
      <div class="stat">
        <div class="k">${esc(c.k)}</div>
        <div class="v">${esc(c.v)}</div>
        <div class="s">${esc(c.s)}</div>
      </div>
    `).join('');
  }

  function renderRateTable(tbodyId, rows, nameLabel = 'Name') {
    const tbody = document.querySelector(`#${tbodyId} tbody`);
    if (!rows || rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="3" class="muted">No data</td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map(r => `
      <tr>
        <td>${esc(r.name ?? r.status)}</td>
        <td>${r.delay_rate !== undefined ? pct(r.delay_rate) : pct(r.pct)}</td>
        <td>${esc(r.count)}</td>
      </tr>
    `).join('');
  }

  function renderStatusTable(rows) {
    const tbody = document.querySelector('#tblStatus tbody');
    if (!rows || rows.length === 0) {
      tbody.innerHTML = '<tr><td colspan="3" class="muted">No data</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map(r => {
      const badge = r.status === 'Delayed' ? 'bad' : (r.status === 'Early' ? 'good' : 'warn');
      return `<tr>
        <td><span class="pill ${badge}">${esc(r.status)}</span></td>
        <td>${esc(r.count)}</td>
        <td>${pct(r.pct)}</td>
      </tr>`;
    }).join('');
  }

  function renderModels(models) {
    const grid = document.getElementById('modelGrid');
    const list = models.scenario_a || [];
    grid.innerHTML = list.map(m => {
      const rep = m.report || {};
      const c0 = rep['0'] || {};
      const c1 = rep['1'] || {};
      const acc = rep['accuracy'];
      return `
        <div class="model-card">
          <h4>${esc(m.name)}</h4>
          <div class="auc">AUC ${m.auc == null ? 'n/a' : num(m.auc, 3)}</div>
          <div class="sub">Accuracy ${acc == null ? 'n/a' : pct(acc)}</div>
          <table>
            <thead><tr><th>Class</th><th>Prec.</th><th>Recall</th><th>F1</th></tr></thead>
            <tbody>
              <tr><td>0 (on-time/early)</td><td>${num(c0.precision)}</td><td>${num(c0.recall)}</td><td>${num(c0['f1-score'])}</td></tr>
              <tr><td>1 (delayed)</td><td>${num(c1.precision)}</td><td>${num(c1.recall)}</td><td>${num(c1['f1-score'])}</td></tr>
            </tbody>
          </table>
        </div>
      `;
    }).join('');

    const sb = models.scenario_b_leaky;
    const sbBox = document.getElementById('scenarioB');
    if (sb) {
      const rep = sb.report || {};
      const c0 = rep['0'] || {}; const c1 = rep['1'] || {};
      sbBox.innerHTML = `
        <div class="model-card" style="border-color:var(--warn); background:var(--warn-soft);">
          <h4>Scenario B (post-shift, LEAKY) — ${esc(sb.name)}</h4>
          <div class="auc" style="color:var(--warn);">AUC ${sb.auc == null ? 'n/a' : num(sb.auc, 3)}</div>
          <div class="sub">Accuracy ${rep.accuracy == null ? 'n/a' : pct(rep.accuracy)} · <strong>Not valid for pre-deadline prediction</strong> (uses shift info).</div>
          <table style="max-width:520px;">
            <thead><tr><th>Class</th><th>Prec.</th><th>Recall</th><th>F1</th></tr></thead>
            <tbody>
              <tr><td>0 (on-time/early)</td><td>${num(c0.precision)}</td><td>${num(c0.recall)}</td><td>${num(c0['f1-score'])}</td></tr>
              <tr><td>1 (delayed)</td><td>${num(c1.precision)}</td><td>${num(c1.recall)}</td><td>${num(c1['f1-score'])}</td></tr>
            </tbody>
          </table>
          <div class="note">${esc(models.scenario_b_note || '')}</div>
        </div>`;
    } else {
      sbBox.innerHTML = `<div class="note">${esc(models.scenario_b_note || 'Scenario B skipped.')}</div>`;
    }
  }

  function renderErrorAnalysis(ea) {
    document.getElementById('bestModelName').textContent = ea.best_model || 'n/a';
    const m = ea.confusion_matrix.matrix || [[0,0],[0,0]];
    const tn = m[0][0], fp = m[0][1], fn = m[1][0], tp = m[1][1];
    document.getElementById('confusionMatrix').innerHTML = `
      <div class="hdr"></div><div class="hdr">Pred 0 (on-time)</div><div class="hdr">Pred 1 (delayed)</div>
      <div class="hdr">Actual 0</div><div class="good">TN ${tn}</div><div class="bad">FP ${fp}</div>
      <div class="hdr">Actual 1</div><div class="bad">FN ${fn}</div><div class="good">TP ${tp}</div>
    `;
    const total = tn + fp + fn + tp;
    document.getElementById('errorStats').innerHTML = `
      <tr><th>False negatives (delayed → predicted on-time)</th><td><strong>${fn}</strong></td></tr>
      <tr><th>False positives (on-time → predicted delayed)</th><td><strong>${fp}</strong></td></tr>
      <tr><th>True positives / True negatives</th><td>${tp} / ${tn}</td></tr>
      <tr><th>Total (test)</th><td>${total}</td></tr>
    `;
    document.getElementById('errorNote').textContent = 'False negatives are the riskiest for planning (missed delays). Consider a lower decision threshold or a higher buffer for high-risk tasks.';
  }

  function renderSuggestion(s) {
    const box = document.getElementById('suggestionBox');
    if (!s) {
      box.innerHTML = '<span class="muted">No sample suggestion available.</span>';
      return;
    }
    const ex = s.example || {};
    box.innerHTML = `
      <div class="small muted">Example task: <span class="mono">${esc(ex.task_creation || '')} → ${esc(ex.due_date || '')}</span> · ${esc(ex.priority || '')} · ${esc(ex.category || '')} · repeated=${esc(ex.is_repeated ?? '')}</div>
      <div class="row">
        <div class="kv"><div class="k">Delay probability</div><div class="v" style="color:${s.delay_probability >= 0.5 ? 'var(--danger)' : 'var(--ok)'}">${pct(s.delay_probability)}</div></div>
        <div class="kv"><div class="k">Base deadline</div><div class="v">${esc(s.base_deadline)}</div></div>
        <div class="kv"><div class="k">Recommended buffer</div><div class="v">${esc(s.recommended_buffer_days)} day(s)</div></div>
        <div class="kv"><div class="k">Suggested deadline</div><div class="v">${esc(s.suggested_deadline)}</div></div>
      </div>
    `;
  }

  function renderMeta(meta) {
    document.getElementById('metaBox').textContent = JSON.stringify(meta, null, 2);
  }

  async function run() {
    const file = fileEl.files && fileEl.files[0];
    if (!file) { setStatus('Please choose a dataset file (.xlsx/.csv) first.', true); return; }
    const sheet = sheetEl.value.trim() || 'Table 1';
    const testSize = parseFloat(testSizeEl.value) || 0.2;

    runBtn.disabled = true;
    setStatus(`Analyzing "${file.name}" ... this may take a moment.`);
    results.style.display = 'none';

    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('sheet', sheet);
      fd.append('test_size', String(testSize));

      const res = await fetch('/api/analyze-delay', { method: 'POST', body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Request failed (${res.status})`);
      }

      renderOverview(data.overview);
      renderStatusTable(data.eda.delay_status_distribution);
      renderRateTable('tblPriority', data.eda.delay_rate_by_priority);
      renderRateTable('tblRepeated', data.eda.delay_rate_by_is_repeated);
      renderRateTable('tblCategory', data.eda.delay_rate_by_category);
      renderRateTable('tblShifted', data.eda.delay_rate_by_is_shifted);
      renderModels(data.models);
      renderErrorAnalysis(data.error_analysis);
      renderSuggestion(data.sample_deadline_suggestion);
      renderMeta({ meta: data.meta, overview: data.overview });

      results.style.display = 'block';
      setStatus(`Analysis complete for "${file.name}".`);
      results.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      console.error(err);
      setStatus(err.message || 'Analysis failed.', true);
    } finally {
      runBtn.disabled = false;
    }
  }

  runBtn.addEventListener('click', run);
  fileEl.addEventListener('change', () => {
    if (fileEl.files && fileEl.files[0]) setStatus(`Selected: ${fileEl.files[0].name}`);
  });
})();
