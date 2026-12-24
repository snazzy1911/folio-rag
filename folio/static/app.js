"use strict";
const $ = (id) => document.getElementById(id);
const icons = {
  chat: "M20 14a4 4 0 0 1-4 4H9l-6 4V7a4 4 0 0 1 4-4h9a4 4 0 0 1 4 4z M8 9h7 M8 13h4",
  files:
    "M7 3h8l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M14 3v6h6M9 13h7M9 17h5",
  bars: "M4 3v17h17M9 15v-4M14 15V5M19 15V8",
  upload: "M3 15v4q0 2 2 2h14q2 0 2-2v-4M12 16V3m-6 6 6-6 6 6",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0a7.5 7.5 0 1 1 15 0M16 16l5 5",
  layers: "m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  down: "m6 9 6 6 6-6",
  right: "m9 6 6 6-6 6",
  spark: "M10 4Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 4M19 2v6m-3-3h6",
  copy: "M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2M16 5V4q0-2-2-2H5Q3 2 3 4v10q0 2 2 2",
  book: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  refresh: "M20 9A8 8 0 0 0 6 6L3 9m0-6v6h6m-5 6a8 8 0 0 0 14 3l3-3m0 6v-6h-6",
  download: "M3 15v4q0 2 2 2h14q2 0 2-2v-4M12 3v13m-6-6 6 6 6-6",
  close: "M5 5l14 14M19 5 5 19",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7",
  external: "M6 18 18 6M7 6h11v11",
  check: "m4 12 6 6L21 5",
};
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function icon(key) {
  const i = el("i");
  i.setAttribute("aria-hidden", "true");
  // Only static paths defined above go through the HTML parser.
  i.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    icons[key] +
    '"/></svg>';
  return i;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((i) => i.replaceWith(icon(i.dataset.icon)));
let docs = [],
  cases = [],
  results = [],
  lastAnswer = "",
  requestId = 0;
const pages = {
  ask: "Document Q&A",
  documents: "Documents",
  evaluation: "Evaluation",
};
function route() {
  const hash = location.hash.slice(2);
  const current = Object.hasOwn(pages, hash) ? hash : "ask";
  for (const id of Object.keys(pages)) $(id).hidden = current !== id;
  $("title").textContent = pages[current];
  document.title = "Folio · " + pages[current];
  $("comparison").hidden = current === "documents";
  $("details").hidden = current === "evaluation";
  $("download").hidden = current !== "evaluation";
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#/" + current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
function warn(err) {
  $("message").hidden = !err;
  $("message").textContent = err?.message || "";
  if (err) $("message").scrollIntoView({ block: "nearest" });
}
async function api(path, method = "GET", body) {
  const headers = { "X-Folio": "1" };
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const r = await fetch("/" + path, { method, body, headers });
  if (r.status === 204) return;
  const json = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Error(
      typeof json.detail === "string"
        ? json.detail
        : "Request failed. Check your input or reload the page.",
    );
  return json;
}
async function action(fn, button) {
  warn();
  if (button) button.disabled = true;
  try {
    await fn();
  } catch (e) {
    warn(e);
  } finally {
    if (button) button.disabled = false;
  }
}
function show(title, text, id) {
  $("sourceTitle").textContent = title;
  $("body").textContent = text;
  $("body").scrollTop = 0;
  $("full").hidden = !id;
  $("full").onclick = () => read(id);
  if (!$("dialog").open) $("dialog").showModal();
}
function read(id) {
  action(async () => {
    $("dialog").close();
    const doc = await api("docs-text/" + id);
    show(doc.name, doc.body);
  });
}
$("close").onclick = () => $("dialog").close();
function openPassage(hit) {
  show(hit.name + " · Passage " + hit.chunk, hit.text, hit.id);
}
function source(doc, rank) {
  const button = el("button", undefined, "source");
  const name = el("span", doc.name);
  const desc = rank
    ? "Passage " + doc.chunk
    : (doc.sample ? "Sample" : "Uploaded") +
      " · " +
      doc.chars.toLocaleString() +
      " characters";
  name.append(el("small", desc));
  button.append(
    rank ? el("span", rank, "badge") : icon("files"),
    name,
    icon(rank ? "external" : "right"),
  );
  button.onclick = () => (rank ? openPassage(doc) : read(doc.id));
  return button;
}
function clearAnswer(text) {
  requestId++;
  lastAnswer = "";
  $("copy").hidden = true;
  $("kind").hidden = true;
  $("num").textContent = 0;
  $("text").textContent = text;
  $("sources").replaceChildren(
    el("p", "Cited passages will appear here.", "empty"),
  );
}
async function ask() {
  clearAnswer("Searching documents…");
  const id = requestId;
  await action(async () => {
    const { hits, answer, kind } = await api("ask", "POST", {
      q: $("q").value,
      mode: $("mode").value,
      generate: $("generate").checked,
    });
    if (requestId !== id) return;
    lastAnswer = answer;
    $("kind").hidden = false;
    $("kind").textContent = kind;
    $("copy").hidden = !hits.length;
    $("num").textContent = hits.length;
    $("text").replaceChildren();
    for (const piece of answer.split(/(\[[123]\])/g)) {
      const hit = /^\[[123]\]$/.test(piece) && hits[Number(piece[1]) - 1];
      if (!hit) {
        $("text").append(piece);
        continue;
      }
      const b = el("button", piece[1], "cite");
      b.setAttribute("aria-label", "Open source " + piece[1]);
      b.onclick = () => openPassage(hit);
      $("text").append(b);
    }
    if (hits.length)
      $("sources").replaceChildren(...hits.map((hit, i) => source(hit, i + 1)));
  }, $("submit"));
  if (requestId === id && !lastAnswer) clearAnswer("Search failed. Try again.");
}
$("question").onsubmit = (e) => {
  e.preventDefault();
  ask();
};
$("copy").onclick = () =>
  action(async () => {
    await navigator.clipboard.writeText(lastAnswer);
    $("copy").replaceChildren(icon("check"));
    setTimeout(() => $("copy").replaceChildren(icon("copy")), 1300);
  });
$("generate").onchange = () =>
  ($("status").textContent = $("generate").checked
    ? "OpenAI generation"
    : "Local retrieval");
function removeButton(label, path, msg) {
  const b = el("button", undefined, "bare");
  b.title = label;
  b.setAttribute("aria-label", label);
  b.append(icon("trash"));
  b.onclick = () =>
    action(async () => {
      if (!confirm(msg)) return;
      await api(path, "DELETE");
      if (path.startsWith("remove/"))
        clearAnswer("The library changed. Ask a question to search again.");
      await refresh();
    }, b);
  return b;
}
function renderLibrary() {
  $("count").textContent = docs.length;
  $("library").replaceChildren();
  $("target").replaceChildren();
  for (const doc of docs) {
    const row = el("div", undefined, "row doc");
    row.append(
      source(doc),
      removeButton(
        "Delete " + doc.name,
        "remove/" + doc.id,
        "Delete " + doc.name + " and all its test questions?",
      ),
    );
    $("library").append(row);
    $("target").append(new Option(doc.name, doc.id));
  }
  if (!docs.length)
    $("library").append(
      el("p", "Upload a document to start searching.", "empty"),
    );
  $("save").disabled = $("submit").disabled = !docs.length;
}
function percent(value) {
  const td = el("td"),
    metric = el("div", undefined, "metric"),
    bar = el("progress");
  bar.max = 1;
  bar.value = value;
  bar.setAttribute("aria-hidden", "true");
  metric.append(bar, (value * 100).toFixed(1) + "%");
  td.append(metric);
  return td;
}
function renderMetrics() {
  $("subtitle").textContent =
    cases.length + " test question" + (cases.length === 1 ? "" : "s");
  $("metrics").replaceChildren();
  for (const r of results) {
    const row = el("tr", undefined, r.strategy),
      name = el("td");
    name.append(el("span"), r.strategy);
    row.append(
      name,
      percent(r.recall_1),
      percent(r.recall_3),
      el("td", r.mrr.toFixed(3)),
      el("td", r.latency_ms.toFixed(3)),
    );
    row.lastChild.append(el("span", " ms", "unit"));
    $("metrics").append(row);
  }
  $("run").disabled = $("download").disabled = !results.length;
  $("note").textContent = results.length
    ? "Document-level ranking · Retrieval time excludes indexing and generation."
    : "Add a document and a test question in Evaluation to compare strategies.";
  $("ranks").replaceChildren();
  for (const c of cases) {
    const row = el("tr"),
      del = el("td");
    del.append(
      removeButton(
        "Delete test question",
        "case/" + c.id,
        "Delete this test question?",
      ),
    );
    row.append(
      el("td", c.q),
      el("td", docs.find((d) => d.id === c.target)?.name),
      ...results.map((r) => el("td", r.ranks[c.id] || "—")),
      del,
    );
    $("ranks").append(row);
  }
}
let reportId = 0;
async function refresh(method = "GET") {
  const id = ++reportId;
  const data = await api("evaluate?report=true", method);
  if (id !== reportId) return;
  docs = data.documents;
  cases = data.cases;
  $("remote").hidden = !data.generation_enabled;
  renderLibrary();
  results = data.results;
  renderMetrics();
}
$("run").onclick = () =>
  action(async () => {
    $("run").textContent = "Running…";
    try {
      await refresh("POST");
      $("note").textContent =
        "Evaluation completed at " +
        new Date().toLocaleTimeString() +
        " · Retrieval only";
    } finally {
      $("run").replaceChildren(icon("refresh"), "Run evaluation");
    }
  }, $("run"));
$("download").onclick = () => {
  const blob = new Blob(
    [JSON.stringify({ documents: docs, cases, results }, null, 2)],
    { type: "application/json" },
  );
  const a = el("a");
  a.href = URL.createObjectURL(blob);
  a.download = "folio-evaluation.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("caseForm").onsubmit = (e) => {
  e.preventDefault();
  action(async () => {
    await api("case", "POST", {
      q: $("test").value,
      target: Number($("target").value),
    });
    $("test").value = "";
    await refresh();
  }, $("save"));
};
$("upload").onclick = () => $("file").click();
$("file").onchange = () =>
  action(async () => {
    const file = $("file").files[0];
    if (!file) return;
    $("file").value = "";
    if (file.size > 2000000) throw Error("Maximum file size is 2 MB.");
    const form = new FormData();
    form.append("file", file);
    await api("upload", "POST", form);
    clearAnswer(
      "Your document is ready. Ask a question to search the library.",
    );
    $("q").value = "";
    await refresh();
    location.hash = "/ask";
    $("q").focus();
  }, $("upload"));
route();
action(async () => {
  await refresh();
  if (docs.length && docs.every((d) => d.sample) && cases.length) {
    $("q").value = "What is the remote work policy?";
    await ask();
  } else {
    clearAnswer(
      docs.length
        ? "Ask a question to see evidence from your documents."
        : "Upload a PDF, TXT or Markdown file to start searching.",
    );
  }
});
