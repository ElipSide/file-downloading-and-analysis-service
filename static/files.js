// Логика страницы «Файлы и расчёты»: список, пагинация, выбор, расчёты.

const DIGITS = ["0","1","2","3","4","5","6","7","8","9"];

const state = {
  page: 1,
  pageSize: 20,
  sort: "desc",
  pages: 0,
  total: 0,
  items: [],
  selected: new Set(), // точечно выбранные имена (сохраняются между страницами)
  allCatalog: false,    // режим «вообще все»
};

function updateSelCount() {
  const pill = el("selCount");
  pill.textContent = state.allCatalog
    ? `Выбрано: все (${fmtInt(state.total)})`
    : `Выбрано: ${fmtInt(state.selected.size)}`;
}

function renderTable() {
  const body = el("filesBody");
  body.innerHTML = "";
  if (!state.items.length) {
    body.innerHTML =
      '<tr><td colspan="4" class="muted" style="padding:20px">Нет скачанных файлов. Запустите скачивание на странице «Скачивание».</td></tr>';
  }
  state.items.forEach((it, i) => {
    const tr = document.createElement("tr");
    const idx = (state.page - 1) * state.pageSize + i + 1;
    const checked = state.allCatalog || state.selected.has(it.name);
    tr.innerHTML = `
      <td><input type="checkbox" data-name="${it.name}" ${checked ? "checked" : ""} ${state.allCatalog ? "disabled" : ""}></td>
      <td class="num">${idx}</td>
      <td class="mono">${it.name}</td>
      <td>${it.downloaded_at_nsk || ""}</td>`;
    body.appendChild(tr);
  });

  body.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.addEventListener("change", () => {
      if (cb.checked) state.selected.add(cb.dataset.name);
      else state.selected.delete(cb.dataset.name);
      updateSelCount();
      syncHeadCheck();
    });
  });

  el("pageInfo").textContent = `${state.pages ? state.page : 0} / ${state.pages}`;
  el("totalInfo").textContent = `Всего файлов: ${fmtInt(state.total)}`;
  el("firstPage").disabled = el("prevPage").disabled = state.page <= 1;
  el("nextPage").disabled = el("lastPage").disabled = state.page >= state.pages;
  syncHeadCheck();
  updateSelCount();
}

function syncHeadCheck() {
  const head = el("headCheck");
  if (state.allCatalog || !state.items.length) {
    head.checked = state.allCatalog && state.items.length > 0;
    head.indeterminate = false;
    return;
  }
  const onPage = state.items.filter((it) => state.selected.has(it.name)).length;
  head.checked = onPage === state.items.length;
  head.indeterminate = onPage > 0 && onPage < state.items.length;
}

async function load() {
  const cid = getCandidateId();
  const q = new URLSearchParams({
    page: state.page,
    page_size: state.pageSize,
    sort: state.sort,
  });
  if (cid) q.set("candidate_id", cid);
  const data = await api("/api/files?" + q.toString());
  state.items = data.items;
  state.total = data.total;
  state.pages = data.pages;
  state.page = data.page;
  renderTable();
}

function selectPage() {
  state.allCatalog = false;
  state.items.forEach((it) => state.selected.add(it.name));
  renderTable();
}

function selectAllCatalog() {
  state.allCatalog = true;
  state.selected.clear();
  renderTable();
}

function clearSelection() {
  state.allCatalog = false;
  state.selected.clear();
  renderTable();
}

// ------------------------------- расчёты ----------------------------------
function renderOverall(overall, total) {
  const max = Math.max(1, ...DIGITS.map((d) => overall[d]));
  el("overallGrid").innerHTML = DIGITS.map((d) => {
    const c = overall[d] || 0;
    const pct = Math.round((c / max) * 100);
    return `<div class="digit-cell">
      <div class="d">цифра ${d}</div>
      <div class="c">${fmtInt(c)}</div>
      <div class="bar"><span style="width:${pct}%"></span></div>
    </div>`;
  }).join("");
  el("overallTotal").textContent = `Всего цифр: ${fmtInt(total)}`;
}

function renderPerFile(perFile) {
  el("perFileHead").innerHTML =
    "<tr><th class='mono'>Файл</th>" +
    DIGITS.map((d) => `<th class="right">${d}</th>`).join("") +
    "<th class='right'>Σ</th></tr>";
  el("perFileBody").innerHTML = perFile
    .map(
      (f) =>
        `<tr><td class="mono">${f.name}</td>` +
        DIGITS.map((d) => `<td class="num">${fmtInt(f.counts[d])}</td>`).join("") +
        `<td class="num"><b>${fmtInt(f.total)}</b></td></tr>`
    )
    .join("");
}

async function calculate() {
  const btn = el("calcBtn");
  const scope = state.allCatalog ? "all" : "selected";
  const names = Array.from(state.selected);
  if (scope === "selected" && names.length === 0) {
    alert("Выберите хотя бы один файл или нажмите «Выбрать вообще все».");
    return;
  }
  btn.disabled = true;
  btn.textContent = "Считаю…";
  try {
    const cid = getCandidateId();
    const res = await api("/api/stats", {
      method: "POST",
      body: JSON.stringify({ candidate_id: cid || null, scope, names }),
    });
    el("resScope").textContent = `Файлов в расчёте: ${fmtInt(res.file_count)}`;
    renderOverall(res.overall, res.overall_total);
    renderPerFile(res.per_file);
    el("resultsCard").classList.remove("hidden");
    el("resultsCard").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    alert("Ошибка расчёта: " + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Произвести расчёты";
  }
}

// ------------------------------- события ----------------------------------
function init() {
  el("cid").value = getCandidateId();

  el("applyCid").addEventListener("click", () => {
    setCandidateId(el("cid").value.trim());
    state.page = 1;
    clearSelection();
    load();
  });
  el("sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    state.page = 1;
    load();
  });
  el("pageSize").addEventListener("change", (e) => {
    state.pageSize = parseInt(e.target.value, 10);
    state.page = 1;
    load();
  });

  el("headCheck").addEventListener("change", (e) => {
    if (state.allCatalog) return;
    if (e.target.checked) state.items.forEach((it) => state.selected.add(it.name));
    else state.items.forEach((it) => state.selected.delete(it.name));
    renderTable();
  });

  el("firstPage").addEventListener("click", () => { state.page = 1; load(); });
  el("prevPage").addEventListener("click", () => { state.page--; load(); });
  el("nextPage").addEventListener("click", () => { state.page++; load(); });
  el("lastPage").addEventListener("click", () => { state.page = state.pages; load(); });

  el("selPage").addEventListener("click", selectPage);
  el("selAll").addEventListener("click", selectAllCatalog);
  el("clearSel").addEventListener("click", clearSelection);
  el("calcBtn").addEventListener("click", calculate);

  load();
}

init();
