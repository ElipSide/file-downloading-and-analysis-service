// Небольшие общие помощники для обеих страниц.

const CANDIDATE_KEY = "candidateId";

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

function getCandidateId() {
  return localStorage.getItem(CANDIDATE_KEY) || "";
}

function setCandidateId(value) {
  if (value) localStorage.setItem(CANDIDATE_KEY, value);
  else localStorage.removeItem(CANDIDATE_KEY);
}

function el(id) {
  return document.getElementById(id);
}

function fmtInt(n) {
  return (n ?? 0).toLocaleString("ru-RU");
}
