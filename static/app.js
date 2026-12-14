import { renderMarkdown } from "/static/md.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const mobile = () => innerWidth <= 900;

const svg = (body) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
const I = {
  plus: svg('<path d="M12 5v14M5 12h14"/>'),
  search: svg('<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>'),
  doc: svg('<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>'),
  gear: svg('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'),
  sun: svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  moon: svg('<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'),
  sidebar: svg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>'),
  x: svg('<path d="M6 6l12 12M18 6L6 18"/>'),
  download: svg('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  clip: svg('<path d="M21 11.5l-8.6 8.6a5 5 0 0 1-7.1-7.1l8.6-8.6a3.3 3.3 0 0 1 4.7 4.7l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4l7.9-7.9"/>'),
  up: svg('<path d="M12 19V5M6 11l6-6 6 6"/>'),
  down: svg('<path d="M12 5v14M6 13l6 6 6-6"/>'),
  stop: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor"/></svg>',
  copy: svg('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/>'),
  check: svg('<path d="M5 12.5l4.5 4.5L19 7"/>'),
  edit: svg('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/>'),
  refresh: svg('<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>'),
  trash: svg('<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>'),
  pin: svg('<path d="M12 17v5M8 3h8l-1 6 3 3v2H6v-2l3-3z"/>'),
  speaker: svg('<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/>'),
};

const S = {
  settings: null, models: [], docs: [], convs: [], conv: null, messages: [],
  model: null, useDocs: true, docIds: null, images: [], streaming: null, query: "",
};

async function api(path, opts = {}) {
  const headers = opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {};
  const r = await fetch(path, { ...opts, headers });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}
const json = (method, body) => ({ method, body: JSON.stringify(body) });

function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 2200);
}

/* ---------- loading data ---------- */

const caps = (name) => (S.models.find((m) => m.name === name || m.name === `${name}:latest`) || {}).capabilities || [];
const canChat = (m) => !m.capabilities.length || m.capabilities.includes("completion");

async function loadModels() {
  try { S.models = await api("/api/models"); } catch { S.models = []; }
}
async function loadDocs() {
  S.docs = await api("/api/documents");
  if (S.docIds) S.docIds = S.docIds.filter((id) => S.docs.some((d) => d.id === id));
  $("#doc-count").textContent = S.docs.length;
}
async function loadConvs() {
  S.convs = await api(`/api/conversations?q=${encodeURIComponent(S.query)}`);
  renderConvs();
}

async function checkStatus() {
  const s = await api("/api/status");
  const b = $("#banner");
  b.hidden = true;
  if (s.error) {
    b.innerHTML = 'Ollama isn\'t running, so nothing can answer yet. Open the Ollama app, then <a href="#" id="retry">check again</a>.';
    b.hidden = false;
    $("#retry").onclick = async (e) => { e.preventDefault(); await loadModels(); fillModelSelect(); checkStatus(); };
  } else if (s.missing.length) {
    b.innerHTML = `A model is missing. Run ${s.missing.map((m) => `<code>ollama pull ${esc(m)}</code>`).join(" and ")} in a terminal, then reload this page.`;
    b.hidden = false;
  }
  if (s.backend === "demo") $("#hint").textContent = "Demo mode: a stand-in model replies so you can try the app. Run without --demo for real answers.";
}

/* ---------- sidebar ---------- */

function groupOf(c) {
  if (c.pinned) return "Pinned";
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const t = c.updated * 1000, day = 864e5;
  if (t >= today) return "Today";
  if (t >= today - day) return "Yesterday";
  if (t >= today - 7 * day) return "Previous 7 days";
  if (t >= today - 30 * day) return "Previous 30 days";
  return "Older";
}

function renderConvs() {
  const list = $("#conv-list");
  list.innerHTML = "";
  if (!S.convs.length) {
    list.innerHTML = `<div class="empty-list">${S.query ? "No chats match that search." : "Your chats will be listed here."}</div>`;
    return;
  }
  let group = null;
  for (const c of S.convs) {
    const g = groupOf(c);
    if (g !== group) { list.insertAdjacentHTML("beforeend", `<div class="group">${g}</div>`); group = g; }
    const a = document.createElement("a");
    a.className = "conv" + (S.conv?.id === c.id ? " active" : "");
    a.href = `#c/${c.id}`;
    a.innerHTML = `<span class="t"></span><span class="acts">
      <button type="button" data-act="pin" title="${c.pinned ? "Unpin" : "Pin"}">${I.pin}</button>
      <button type="button" data-act="rename" title="Rename">${I.edit}</button>
      <button type="button" data-act="delete" title="Delete">${I.trash}</button></span>`;
    $(".t", a).textContent = c.title;
    a.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      e.preventDefault();
      convAction(c, b.dataset.act, a);
    });
    list.append(a);
  }
}

async function convAction(c, act, el) {
  if (act === "pin") {
    await api(`/api/conversations/${c.id}`, json("PATCH", { pinned: !c.pinned }));
    loadConvs();
  } else if (act === "delete") {
    if (!confirm(`Delete "${c.title}"? This can't be undone.`)) return;
    await api(`/api/conversations/${c.id}`, { method: "DELETE" });
    if (S.conv?.id === c.id) newChat();
    loadConvs();
  } else if (act === "rename") {
    const input = document.createElement("input");
    input.value = c.title;
    $(".t", el).replaceWith(input);
    $(".acts", el).hidden = true;
    input.focus();
    input.select();
    let done = false;
    const save = async (keep) => {
      if (done) return;
      done = true;
      const title = input.value.trim();
      if (keep && title && title !== c.title) {
        await api(`/api/conversations/${c.id}`, json("PATCH", { title }));
        if (S.conv?.id === c.id) { S.conv.title = title; document.title = `${title} - DocChat`; }
      }
      loadConvs();
    };
    input.addEventListener("click", (e) => e.preventDefault());
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); save(true); }
      if (e.key === "Escape") save(false);
    });
    input.addEventListener("blur", () => save(true));
  }
}

/* ---------- conversation switching ---------- */

function newChat() {
  stopStreaming(true);
  S.conv = null;
  S.messages = [];
  S.model = S.settings.chat_model;
  S.useDocs = true;
  S.docIds = null;
  if (location.hash) history.pushState(null, "", location.pathname);
  document.title = "DocChat";
  syncControls();
  renderThread();
  renderConvs();
  if (mobile()) $("#app").classList.add("side-closed");
  $("#input").focus();
}

async function openConv(id) {
  stopStreaming(true);
  let c;
  try { c = await api(`/api/conversations/${id}`); } catch { newChat(); return; }
  S.conv = c;
  S.messages = c.messages;
  S.model = c.model || S.settings.chat_model;
  S.useDocs = c.use_docs;
  S.docIds = c.doc_ids;
  document.title = `${c.title} - DocChat`;
  syncControls();
  renderThread();
  renderConvs();
  if (mobile()) $("#app").classList.add("side-closed");
}

function route() {
  const m = location.hash.match(/^#c\/(\w+)/);
  if (m) openConv(m[1]); else newChat();
}

/* ---------- top bar controls ---------- */

function fillModelSelect() {
  const sel = $("#model");
  const chat = S.models.filter(canChat);
  sel.innerHTML = chat.map((m) => `<option value="${esc(m.name)}">${esc(m.name)}${m.capabilities.includes("vision") ? "  (sees images)" : ""}</option>`).join("");
  const cur = S.model || S.settings.chat_model;
  if (cur && !chat.some((m) => m.name === cur || m.name === `${cur}:latest`)) {
    sel.insertAdjacentHTML("afterbegin", `<option value="${esc(cur)}">${esc(cur)} (not installed)</option>`);
  }
  const match = chat.find((m) => m.name === cur) || chat.find((m) => m.name === `${cur}:latest`);
  sel.value = match ? match.name : cur;
}

function syncControls() {
  fillModelSelect();
  const pill = $("#docs-toggle");
  if (!S.docs.length) {
    pill.innerHTML = `${I.doc}<span>Add documents</span>`;
    pill.setAttribute("aria-pressed", "false");
    pill.title = "Add PDFs or Word files to answer from";
  } else {
    const n = S.docIds ? S.docIds.length : S.docs.length;
    const label = !S.useDocs ? "Documents off" : S.docIds ? `${n} of ${S.docs.length} documents` : (S.docs.length === 1 ? "1 document" : `All ${S.docs.length} documents`);
    pill.innerHTML = `${I.doc}<span>${label}</span>`;
    pill.setAttribute("aria-pressed", String(S.useDocs));
    pill.title = S.useDocs ? "Answers use your documents. Click to turn off for this chat." : "Click to answer from your documents again";
  }
  $("#export").disabled = !S.conv;
  renderAttach();
}

async function saveConvSettings(fields) {
  if (S.conv) await api(`/api/conversations/${S.conv.id}`, json("PATCH", fields));
}

/* ---------- thread rendering ---------- */

function welcome() {
  const w = document.createElement("div");
  w.className = "welcome";
  const n = S.docs.length;
  w.innerHTML = `<h1>What are you working on?</h1>
    <p>${n ? `Ask anything, or ask about your ${n} document${n > 1 ? "s" : ""}. Answers taken from documents show which page they came from.`
           : "Ask anything. Add PDFs or Word files and it will answer from them and show the page it used."}</p>
    <div class="suggest"></div>`;
  const items = n ? [
    ["Summarise a document", `${S.docs[0].name}`, `Summarise ${S.docs[0].name} in a few short paragraphs.`],
    ["Pull out the key facts", "numbers, dates, definitions", "List the most important numbers, dates and definitions in my documents."],
    ["Find the conclusions", "and what supports them", "What are the main conclusions in the documents, and what evidence supports them?"],
    ["Ask your own question", "type it below", null],
  ] : [
    ["Explain a concept", "with a small example", "Explain how a Kalman filter works, with a simple example."],
    ["Write some code", "Python, with comments", "Write a Python function that removes duplicate rows from a CSV file."],
    ["Draft an email", "short and polite", "Draft a short, polite email asking my professor for a one-week deadline extension."],
    ["Chat with a PDF", "add a document first", "docs"],
  ];
  for (const [title, sub, action] of items) {
    const b = document.createElement("button");
    b.type = "button";
    b.innerHTML = `${esc(title)}<small>${esc(sub)}</small>`;
    b.onclick = () => {
      if (action === "docs") openDrawer("docs");
      else if (action) send(action);
      else $("#input").focus();
    };
    $(".suggest", w).append(b);
  }
  return w;
}

function renderThread() {
  const t = $("#thread");
  t.innerHTML = "";
  if (!S.messages.length) { t.append(welcome()); return; }
  S.messages.forEach((m, i) => t.append(m.role === "user" ? userEl(m) : assistantEl(m, i === S.messages.length - 1)));
  t.scrollTo({ top: t.scrollHeight, behavior: "instant" });
}

function toolBtn(icon, title, fn) {
  const b = document.createElement("button");
  b.type = "button";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.innerHTML = I[icon];
  b.onclick = () => fn(b);
  return b;
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    if (btn) { btn.innerHTML = I.check; setTimeout(() => (btn.innerHTML = I.copy), 1200); }
  } catch { toast("Couldn't copy. Select the text and press Ctrl+C."); }
}

function userEl(m) {
  const el = document.createElement("div");
  el.className = "msg user";
  el._msg = m;
  if (m.images?.length) {
    const w = document.createElement("div");
    w.className = "imgs";
    for (const b64 of m.images) {
      const img = new Image();
      img.src = `data:image/jpeg;base64,${b64}`;
      img.alt = "Attached image";
      w.append(img);
    }
    el.append(w);
  }
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = m.content;
  const tools = document.createElement("div");
  tools.className = "tools";
  tools.append(toolBtn("copy", "Copy", (b) => copyText(m.content, b)));
  if (m.id) tools.append(toolBtn("edit", "Edit and resend", () => editMessage(el, m)));
  el.append(bubble, tools);
  return el;
}

function editMessage(el, m) {
  if (S.streaming) return;
  const box = document.createElement("div");
  box.className = "edit-box";
  box.innerHTML = `<textarea></textarea><div><button type="button" class="ghost">Cancel</button><button type="button" class="solid">Send</button></div>`;
  const ta = $("textarea", box);
  ta.value = m.content;
  $(".bubble", el).replaceWith(box);
  $(".tools", el).hidden = true;
  ta.focus();
  const [cancel, ok] = $$("button", box);
  cancel.onclick = () => renderThread();
  ok.onclick = () => { if (ta.value.trim()) send(ta.value.trim(), { editId: m.id, images: m.images }); };
  ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ok.click(); } });
}

function assistantEl(m, isLast) {
  const el = document.createElement("div");
  el.className = "msg assistant" + (isLast ? " last" : "");
  el._msg = m;
  el.innerHTML = `<div class="status-line" hidden><span class="dots"><i></i><i></i><i></i></span><span class="s"></span></div>
    <details class="thinking" hidden><summary>Reasoning</summary><div class="t"></div></details>
    <div class="answer"></div><div class="src-strip" hidden></div><div class="tools"></div>`;
  fillAssistant(el, m, false, isLast);
  return el;
}

function statsText(m) {
  const s = m.stats || {};
  const parts = [m.model];
  if (s.tokens) parts.push(`${s.tokens} tokens`);
  if (s.tokens_per_s) parts.push(`${s.tokens_per_s} tokens/s`);
  if (s.seconds) parts.push(`${s.seconds} s`);
  if (s.stopped) parts.push("stopped");
  return parts.filter(Boolean).join(", ");
}

function fillAssistant(el, m, live, isLast = false) {
  const th = $("details.thinking", el);
  if (m.thinking) {
    th.hidden = false;
    $(".t", th).textContent = m.thinking;
    $("summary", th).textContent = live && !m.content ? "Thinking..." : "Reasoning";
  }
  const ans = $(".answer", el);
  ans.innerHTML = renderMarkdown(m.content || "", m.sources?.length || 0);
  if (live && m.content) (ans.lastElementChild || ans).classList.add("caret");

  const strip = $(".src-strip", el);
  strip.innerHTML = "";
  if (m.sources?.length) {
    const cited = m.stats?.cited;
    const show = cited ? m.sources.map((s, i) => [s, i + 1]).filter(([, n]) => cited.includes(n)) : [];
    for (const [s, n] of show) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "src-chip";
      b.innerHTML = `<b>${n}</b><span></span>`;
      $("span", b).textContent = `${s.doc}, ${s.unit || "page"} ${s.page}`;
      b.onclick = () => openSources(m, n);
      strip.append(b);
    }
    const all = document.createElement("button");
    all.type = "button";
    all.className = "src-chip";
    all.innerHTML = `<span>${live ? "Searching" : "Searched"} ${m.sources.length} passages</span>`;
    all.onclick = () => openSources(m);
    strip.append(all);
    strip.hidden = false;
  } else if (m.sources && !live) {
    strip.innerHTML = '<span class="src-chip"><span>No matching passages in your documents</span></span>';
    strip.hidden = false;
  }

  const tools = $(".tools", el);
  tools.innerHTML = "";
  if (!live) {
    tools.append(toolBtn("copy", "Copy", (b) => copyText(m.content, b)));
    if (isLast) tools.append(toolBtn("refresh", "Regenerate", () => send("", { regenerate: true })));
    if ("speechSynthesis" in window) tools.append(toolBtn("speaker", "Read aloud", () => speak(ans.innerText)));
    const st = document.createElement("span");
    st.className = "stats";
    st.textContent = statsText(m);
    tools.append(st);
  }
}

function speak(text) {
  if (speechSynthesis.speaking) { speechSynthesis.cancel(); return; }
  speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

function setStatus(el, text) {
  const s = $(".status-line", el);
  s.hidden = !text;
  if (text) $(".s", s).textContent = text;
}

function nearBottom() {
  const t = $("#thread");
  return t.scrollHeight - t.scrollTop - t.clientHeight < 140;
}

/* ---------- sending and streaming ---------- */

async function send(text, opts = {}) {
  if (S.streaming) return;
  const images = opts.images || (opts.regenerate || opts.editId ? null : S.images.slice());
  if (!text.trim() && !opts.regenerate && !images?.length) return;
  try {
    if (!S.conv) {
      S.conv = await api("/api/conversations", { method: "POST" });
      history.replaceState(null, "", `#c/${S.conv.id}`);
      S.convs.unshift(S.conv);
      renderConvs();
    }
  } catch (e) { toast(e.message); return; }

  if (opts.regenerate) {
    const lu = S.messages.map((m) => m.role).lastIndexOf("user");
    S.messages = S.messages.slice(0, lu + 1);
  } else if (opts.editId != null) {
    S.messages = S.messages.slice(0, S.messages.findIndex((m) => m.id === opts.editId));
  }
  renderThread();
  const t = $("#thread");
  if (!S.messages.length) t.innerHTML = "";
  $$(".msg.last", t).forEach((e) => e.classList.remove("last"));

  let pendingEl = null;
  if (!opts.regenerate) {
    const pending = { role: "user", content: text, images };
    S.messages.push(pending);
    pendingEl = userEl(pending);
    t.append(pendingEl);
  }
  if (!opts.regenerate && opts.editId == null) {
    $("#input").value = "";
    S.images = [];
    autosize();
    renderAttach();
  }

  const live = { role: "assistant", content: "", thinking: "", sources: null, stats: null, model: S.model };
  const el = assistantEl(live, true);
  el.classList.add("live");
  fillAssistant(el, live, true);
  setStatus(el, "Starting");
  t.append(el);
  t.scrollTo({ top: t.scrollHeight, behavior: "instant" });

  const controller = new AbortController();
  S.streaming = { controller, convId: S.conv.id };
  setSendMode(true);
  let finished = false, queued = false;
  const paint = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      if (finished) return;
      const stick = nearBottom();
      fillAssistant(el, live, true);
      if (stick) t.scrollTo({ top: t.scrollHeight, behavior: "instant" });
    });
  };
  const handle = (ev) => {
    switch (ev.type) {
      case "user":
        if (pendingEl) {
          S.messages[S.messages.length - 1] = ev.message;
          const fresh = userEl(ev.message);
          pendingEl.replaceWith(fresh);
          pendingEl = fresh;
        }
        break;
      case "status": setStatus(el, ev.text); break;
      case "sources": live.sources = ev.sources; paint(); break;
      case "thinking": setStatus(el, ""); live.thinking += ev.text; paint(); break;
      case "token": setStatus(el, ""); live.content += ev.text; paint(); break;
      case "done":
        finished = true;
        Object.assign(live, ev.message);
        S.messages.push(ev.message);
        el.classList.remove("live");
        fillAssistant(el, ev.message, false, true);
        S.streaming = null;
        setSendMode(false);
        break;
      case "title":
        S.conv.title = ev.title;
        document.title = `${ev.title} - DocChat`;
        break;
      case "error":
        setStatus(el, "");
        el.insertAdjacentHTML("beforeend", `<div class="error">${esc(ev.text)}</div>`);
        break;
    }
  };

  try {
    const r = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" }, signal: controller.signal,
      body: JSON.stringify({
        conversation_id: S.conv.id, text, images, model: S.model, use_docs: S.useDocs, doc_ids: S.docIds,
        regenerate: !!opts.regenerate, edit_id: opts.editId ?? null,
      }),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let k;
      while ((k = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, k);
        buf = buf.slice(k + 2);
        for (const line of block.split("\n")) if (line.startsWith("data: ")) handle(JSON.parse(line.slice(6)));
      }
    }
  } catch (e) {
    if (e.name !== "AbortError") { setStatus(el, ""); el.insertAdjacentHTML("beforeend", `<div class="error">${esc(e.message)}</div>`); }
  } finally {
    if (!finished) {
      el.classList.remove("live");
      setStatus(el, "");
      S.streaming = null;
      setSendMode(false);
    }
    loadConvs();
  }
}

// Stop asks the server to finish early; it keeps the text written so far and sends it back as usual.
// When the user leaves the chat (leave = true) the page also stops listening.
function stopStreaming(leave = false) {
  if (!S.streaming) return;
  fetch("/api/chat/stop", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ conversation_id: S.streaming.convId }) });
  if (leave) { S.streaming.controller.abort(); S.streaming = null; setSendMode(false); }
}

function setSendMode(streaming) {
  const b = $("#send");
  b.innerHTML = streaming ? I.stop : I.up;
  b.title = streaming ? "Stop (Esc)" : "Send (Enter)";
  b.setAttribute("aria-label", streaming ? "Stop" : "Send");
  updateSendState();
}

function updateSendState() {
  $("#send").disabled = !S.streaming && !$("#input").value.trim() && !S.images.length;
}

function autosize() {
  const ta = $("#input");
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
  updateSendState();
}

/* ---------- attachments ---------- */

function shrink(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(1, 1280 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * s);
      c.height = Math.round(img.height * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      resolve(c.toDataURL("image/jpeg", 0.88).split(",")[1]);
    };
    img.onerror = () => reject(new Error(`${file.name} isn't an image the browser can read`));
    img.src = URL.createObjectURL(file);
  });
}

async function routeFiles(files) {
  const imgs = files.filter((f) => f.type.startsWith("image/"));
  const docs = files.filter((f) => !f.type.startsWith("image/"));
  for (const f of imgs) {
    try { S.images.push(await shrink(f)); } catch (e) { toast(e.message); }
  }
  renderAttach();
  if (docs.length) uploadDocs(docs);
}

function renderAttach() {
  const row = $("#attach-row");
  row.innerHTML = "";
  S.images.forEach((b64, i) => {
    const d = document.createElement("div");
    d.className = "att";
    d.innerHTML = `<img alt="Image to send" src="data:image/jpeg;base64,${b64}"><button type="button" aria-label="Remove image">${I.x}</button>`;
    $("button", d).onclick = () => { S.images.splice(i, 1); renderAttach(); };
    row.append(d);
  });
  if (S.images.length && S.models.length && !caps(S.model).includes("vision")) {
    row.insertAdjacentHTML("beforeend", `<span class="vision-warn">${esc(S.model)} can't see images. Pick a model marked "sees images", for example after <code>ollama pull gemma3:4b</code>.</span>`);
  }
  row.hidden = !row.children.length;
  updateSendState();
}

/* ---------- side panel: sources and documents ---------- */

function openDrawer(tab) {
  $("#drawer").hidden = false;
  selectTab(tab);
}
function closeDrawer() { $("#drawer").hidden = true; }
function selectTab(tab) {
  $$(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
  $("#panel-sources").hidden = tab !== "sources";
  $("#panel-docs").hidden = tab !== "docs";
  if (tab === "docs") renderDocs();
}

function openSources(m, n) {
  const p = $("#panel-sources");
  p.innerHTML = "";
  if (!m?.sources?.length) {
    p.innerHTML = '<p class="query">This answer didn\'t use your documents.</p>';
  } else {
    if (m.stats?.query) {
      const q = document.createElement("p");
      q.className = "query";
      q.textContent = `Searched for: ${m.stats.query}`;
      p.append(q);
    }
    const cited = m.stats?.cited;
    m.sources.forEach((s, i) => {
      const card = document.createElement("article");
      card.className = "src" + (n === i + 1 ? " hl" : "");
      card.id = `src-${i + 1}`;
      const tag = cited ? `<span class="tag${cited.includes(i + 1) ? "" : " off"}">${cited.includes(i + 1) ? "cited" : "not cited"}</span>` : "";
      card.innerHTML = `<header><b>[${i + 1}]</b><span class="n"></span>${tag}</header><div class="meta"></div><p></p>`;
      $(".n", card).textContent = s.doc;
      const unit = (s.unit || "page").replace(/^./, (c) => c.toUpperCase());
      $(".meta", card).textContent = `${unit} ${s.page}. Meaning match ${s.similarity}${s.keyword ? `, keyword score ${s.keyword}` : ""}`;
      $("p", card).textContent = s.text;
      p.append(card);
    });
  }
  openDrawer("sources");
  if (n) $(`#src-${n}`, p)?.scrollIntoView({ block: "nearest" });
}

const size = (b) => (b < 1e6 ? `${Math.max(1, Math.round(b / 1e3))} KB` : `${(b / 1e6).toFixed(1)} MB`);

function renderDocs() {
  const ul = $("#doc-list");
  ul.innerHTML = "";
  if (!S.docs.length) { ul.innerHTML = '<li class="none">No documents yet.</li>'; return; }
  for (const d of S.docs) {
    const li = document.createElement("li");
    li.innerHTML = `<input type="checkbox" title="Search this document in the current chat"><span class="ic">${I.doc}</span>
      <span class="nm"><div></div><small></small></span><button type="button" class="icon-btn" title="Remove document">${I.trash}</button>`;
    const cb = $("input", li);
    cb.checked = !S.docIds || S.docIds.includes(d.id);
    $(".nm div", li).textContent = d.name;
    $(".nm small", li).textContent = `${d.kind}, ${d.sections} ${d.unit}${d.sections === 1 ? "" : "s"}, ${d.chunks} chunks, ${size(d.bytes)}`;
    cb.onchange = async () => {
      const on = $$("#doc-list input[type=checkbox]").map((c, i) => (c.checked ? S.docs[i].id : null)).filter(Boolean);
      S.docIds = on.length === S.docs.length ? null : on;
      await saveConvSettings({ doc_ids: S.docIds });
      syncControls();
    };
    $("button", li).onclick = async () => {
      if (!confirm(`Remove ${d.name}? Its search index is deleted too.`)) return;
      await api(`/api/documents/${d.id}`, { method: "DELETE" });
      await loadDocs();
      renderDocs();
      syncControls();
    };
    ul.append(li);
  }
}

async function uploadDocs(files) {
  if (!files.length) return;
  openDrawer("docs");
  const msg = $("#upload-msg");
  msg.textContent = `Reading and indexing ${files.length} file${files.length > 1 ? "s" : ""}. Large PDFs can take a minute.`;
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f));
  const line = (text, cls) => { const d = document.createElement("div"); d.textContent = text; if (cls) d.className = cls; return d; };
  try {
    const r = await api("/api/documents", { method: "POST", body: fd });
    msg.innerHTML = "";
    if (r.added.length) msg.append(line(`Added ${r.added.map((d) => d.name).join(", ")}.`));
    r.errors.forEach((e) => msg.append(line(e, "bad")));
  } catch (e) {
    msg.innerHTML = "";
    msg.append(line(e.message, "bad"));
  }
  await loadDocs();
  renderDocs();
  syncControls();
  if (!S.messages.length) renderThread();
}

/* ---------- settings ---------- */

function openSettings() {
  const f = $("#settings-form");
  const s = S.settings;
  const chat = S.models.filter(canChat).map((m) => m.name);
  let embed = S.models.filter((m) => m.capabilities.includes("embedding")).map((m) => m.name);
  if (!embed.length) embed = S.models.map((m) => m.name);
  const opts = (names, cur) => [...new Set([cur, ...names])].map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
  $("#set-chat-model").innerHTML = opts(chat, s.chat_model);
  $("#set-embed-model").innerHTML = opts(embed, s.embed_model);
  f.chat_model.value = s.chat_model;
  f.embed_model.value = s.embed_model;
  f.system_prompt.value = s.system_prompt;
  f.temperature.value = s.temperature;
  $("#temp-out").textContent = s.temperature;
  f.top_k.value = s.top_k;
  f.show_thinking.checked = s.show_thinking;
  $("#settings-err").textContent = "";
  $("#settings").showModal();
}

async function saveSettings(e) {
  e.preventDefault();
  const f = $("#settings-form");
  const values = {
    chat_model: f.chat_model.value, embed_model: f.embed_model.value, system_prompt: f.system_prompt.value.trim(),
    temperature: Number(f.temperature.value), top_k: Number(f.top_k.value), show_thinking: f.show_thinking.checked,
  };
  try {
    const changedDefault = values.chat_model !== S.settings.chat_model;
    S.settings = await api("/api/settings", json("PUT", values));
    if (changedDefault && !S.conv) S.model = S.settings.chat_model;
    $("#settings").close();
    syncControls();
    checkStatus();
    toast("Settings saved");
  } catch (err) {
    $("#settings-err").textContent = err.message;
  }
}

/* ---------- theme ---------- */

function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("docchat-theme", t);
  $(".i-theme").innerHTML = t === "dark" ? I.sun : I.moon;
  $("#theme-label").textContent = t === "dark" ? "Light mode" : "Dark mode";
}

/* ---------- wiring ---------- */

function wire() {
  const icons = { "#close-sidebar": "sidebar", "#open-sidebar": "sidebar", "#export": "download", "#attach": "clip",
    "#send": "up", "#close-drawer": "x", "#to-bottom": "down" };
  for (const [sel, name] of Object.entries(icons)) $(sel).innerHTML = I[name];
  for (const span of $$("[class^='i-']")) {
    const name = span.className.slice(2);
    if (I[name]) span.innerHTML = I[name];
  }
  applyTheme(document.documentElement.dataset.theme);

  $("#new-chat").onclick = newChat;
  $("#close-sidebar").onclick = () => $("#app").classList.add("side-closed");
  $("#open-sidebar").onclick = () => $("#app").classList.remove("side-closed");
  $("#toggle-theme").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  $("#open-docs").onclick = () => openDrawer("docs");
  $("#open-settings").onclick = openSettings;
  $("#close-drawer").onclick = closeDrawer;
  $$(".tabs button").forEach((b) => (b.onclick = () => selectTab(b.dataset.tab)));
  $("#export").onclick = () => { if (S.conv) location.href = `/api/conversations/${S.conv.id}/export`; };

  let timer;
  $("#search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { S.query = e.target.value.trim(); loadConvs(); }, 200);
  });

  $("#model").onchange = (e) => { S.model = e.target.value; saveConvSettings({ model: S.model }); renderAttach(); };
  $("#docs-toggle").onclick = () => {
    if (!S.docs.length) { openDrawer("docs"); return; }
    S.useDocs = !S.useDocs;
    saveConvSettings({ use_docs: S.useDocs });
    syncControls();
  };

  const input = $("#input");
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
  });
  input.addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
    if (files.length) { e.preventDefault(); routeFiles(files); }
  });
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    if (S.streaming) stopStreaming(); else send(input.value.trim());
  });
  $("#attach").onclick = () => $("#file-input").click();
  $("#file-input").onchange = (e) => { routeFiles([...e.target.files]); e.target.value = ""; };
  $("#doc-input").onchange = (e) => { uploadDocs([...e.target.files]); e.target.value = ""; };

  const drop = $("#drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  const overlay = $("#drop-overlay");
  let depth = 0;
  addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { depth++; overlay.hidden = false; } });
  addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) overlay.hidden = true; });
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    overlay.hidden = true;
    drop.classList.remove("over");
    const files = [...(e.dataTransfer?.files || [])];
    if (files.length) routeFiles(files);
  });

  const thread = $("#thread");
  thread.addEventListener("click", (e) => {
    const cite = e.target.closest(".cite");
    if (cite) { openSources(cite.closest(".msg")._msg, Number(cite.dataset.n)); return; }
    const cc = e.target.closest(".copy-code");
    if (cc) {
      navigator.clipboard.writeText(cc.closest(".code").querySelector("code").textContent)
        .then(() => { cc.textContent = "Copied"; setTimeout(() => (cc.textContent = "Copy"), 1200); });
    }
  });
  thread.addEventListener("scroll", () => {
    $(".topbar").classList.toggle("scrolled", thread.scrollTop > 0);
    $("#to-bottom").hidden = nearBottom();
  });
  $("#to-bottom").onclick = () => thread.scrollTo({ top: thread.scrollHeight });

  const f = $("#settings-form");
  f.addEventListener("submit", saveSettings);
  f.temperature.addEventListener("input", () => ($("#temp-out").textContent = f.temperature.value));
  $("#settings-cancel").onclick = () => $("#settings").close();

  addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); newChat(); }
    else if (e.key === "Escape") {
      if (S.streaming) stopStreaming();
      else if (!$("#drawer").hidden && !$("#settings").open) closeDrawer();
    }
  });
  addEventListener("hashchange", route);
}

async function init() {
  wire();
  if (mobile()) $("#app").classList.add("side-closed");
  S.settings = await api("/api/settings");
  S.model = S.settings.chat_model;
  await Promise.all([loadModels(), loadDocs(), loadConvs()]);
  checkStatus();
  route();
  autosize();
  requestAnimationFrame(() => $("#app").classList.add("ready"));
}

init();
