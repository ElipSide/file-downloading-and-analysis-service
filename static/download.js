// Логика страницы скачивания: запуск процесса и опрос статуса.

let polling = null;

const STATUS_LABEL = {
  idle: "ожидание",
  running: "скачивание",
  waiting: "пауза",
  completed: "готово",
  error: "ошибка",
};

function render(s) {
  const status = s.status || "idle";
  const badge = el("statusBadge");
  badge.className = "badge " + status;
  badge.textContent = STATUS_LABEL[status] || status;

  el("mStart").textContent = s.started_at_nsk || "—";
  el("mBatches").textContent = fmtInt(s.batches);
  el("mDownloaded").textContent = fmtInt(s.downloaded);
  el("mStored").textContent = fmtInt(s.stored_total);

  const total = s.batch_total || 0;
  const done = s.batch_done || 0;
  el("batchCounter").textContent = `${done} из ${total}`;
  const pct = total ? Math.round((done / total) * 100) : 0;
  el("batchBar").style.width = pct + "%";

  const msg = el("message");
  let text = s.message || "";
  if (status === "waiting" && s.wait_seconds) {
    text += ` (осталось ~${s.wait_seconds} с)`;
  }
  msg.textContent = text;
  msg.className = "message" + (status === "error" ? " err" : "");

  const finished = el("finished");
  if (status === "completed" || status === "error") {
    finished.classList.remove("hidden");
    finished.textContent =
      (status === "completed" ? "✅ Завершено" : "⛔ Остановлено") +
      (s.finished_at_nsk ? ` в ${s.finished_at_nsk} (НСК). ` : ". ") +
      `Пропущено файлов: ${fmtInt(s.skipped)}.`;
  } else {
    finished.classList.add("hidden");
  }

  const running = status === "running" || status === "waiting";
  el("startBtn").disabled = running;
  el("startBtn").textContent = running ? "Скачивание идёт…" : "Скачать данные";
}

async function poll() {
  try {
    const s = await api("/api/status");
    render(s);
    if (s.status !== "running" && s.status !== "waiting") {
      clearInterval(polling);
      polling = null;
    }
  } catch (e) {
    el("message").textContent = "Ошибка опроса статуса: " + e.message;
  }
}

function startPolling() {
  if (polling) return;
  poll();
  polling = setInterval(poll, 1000);
}

async function start() {
  const cid = el("cid").value.trim();
  setCandidateId(cid);
  el("startBtn").disabled = true;
  try {
    await api("/api/start", {
      method: "POST",
      body: JSON.stringify({ candidate_id: cid || null }),
    });
    startPolling();
  } catch (e) {
    el("message").textContent = "Не удалось запустить: " + e.message;
    el("startBtn").disabled = false;
  }
}

async function init() {
  const cfg = await api("/api/config").catch(() => ({}));
  const stored = getCandidateId();
  el("cid").value = stored || cfg.default_candidate_id || "";
  el("cidHint").textContent = cfg.default_candidate_id
    ? `по умолчанию: ${cfg.default_candidate_id}`
    : "";
  el("startBtn").addEventListener("click", start);

  // Если процесс уже идёт (например, после перезагрузки страницы) — подхватим.
  const s = await api("/api/status").catch(() => ({ status: "idle" }));
  render(s);
  if (s.status === "running" || s.status === "waiting") startPolling();
}

init();
