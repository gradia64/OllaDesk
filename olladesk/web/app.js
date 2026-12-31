// Companion web di OllaDesk: abbinamento, lettura e invio dei messaggi.
// Nessuna libreria esterna: la pagina funziona anche senza internet.
// L'HTML dei messaggi arriva già reso (ed escapato) dal server con md.py.
"use strict";

const $ = (id) => document.getElementById(id);

// testi nella lingua di OllaDesk sul PC (/api/i18n): la chiave è il testo
// italiano, che resta anche se le traduzioni non arrivano
let STRINGS = {};
function tr(s) { return STRINGS[s] || s; }
// tr con segnaposto: trf("Elimina {name}", { name })
function trf(s, vars) {
  return tr(s).replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
}

async function loadStrings() {
  try {
    const res = await fetch("/api/i18n", { credentials: "same-origin", cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      STRINGS = data.strings || {};
      document.documentElement.lang = data.lang || "it";
    }
  } catch (e) { /* PC non raggiungibile: testi in italiano */ }
  for (const e of document.querySelectorAll("[data-i18n]")) e.textContent = tr(e.textContent.trim());
  for (const e of document.querySelectorAll("[data-i18n-attr]")) {
    for (const a of e.dataset.i18nAttr.split(" ")) {
      const v = e.getAttribute(a);
      if (v) e.setAttribute(a, tr(v));
    }
  }
}
const VIEWS = ["loading", "pair", "list", "models", "chat"];

let currentId = null;     // conversazione aperta (null = nuova)
let inChat = false;       // vista conversazione (o nuova) attiva
let stream = null;        // EventSource della conversazione aperta
let pending = null;       // risposta in costruzione: {box, body, think, thinkBody}
let busy = false;         // il PC sta elaborando (qualsiasi conversazione)
let activeHere = false;   // l'elaborazione riguarda la conversazione aperta
let haveModels = false;
let atts = [];            // allegati della barra di scrittura: {name, state, id, chip}
let sentNew = null;       // chat appena creata da qui: {id, after} della risposta all'invio
let thinking = {};        // modello → livelli di ragionamento dichiarati e livello in uso
let levelsRead = 0;       // letture dei modelli partite…
let levelsShown = 0;      // …e l'ultima mostrata: una più vecchia, in ritardo, non conta
const levelWanted = new Map();        // modello → livello in salvataggio: l'invio lo aspetta
let levelQueue = Promise.resolve();   // un salvataggio alla volta: vince l'ultima scelta
let thinkTouch = 0;       // tocchi su 🧠 e sul livello: chi arriva dopo non li annulla
let viewNow = 0;             // cambia a ogni apertura: riconosce chi risponde a una vista chiusa
let sendingIn = null;     // vista con un invio in partenza
let answersEnded = 0;     // elaborazioni finite: una breve può finire prima della conferma dell'invio
const SAVE_TIMEOUT = 10000;   // ms: un PC che non risponde non blocca l'invio per sempre
const MAX_SIDE = 1600;    // lato lungo delle foto caricate (px)

function store(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    localStorage.setItem(key, value);
  } catch (e) { /* archiviazione non disponibile */ }
  return null;
}

function show(view) {
  for (const v of VIEWS) $("view-" + v).hidden = v !== view;
  inChat = view === "chat";
  $("back").hidden = !inChat && view !== "models";
  $("models-btn").hidden = view !== "list";
  $("new-chat").hidden = view !== "list";
  $("refresh").hidden = view !== "list" && view !== "chat";
  $("composer").hidden = !inChat;
  $("chat-menu").hidden = true;   // showChat lo mostra per le chat già salvate
  closeMenu();
  document.getElementById("copybox")?.remove();   // ripiego di ⧉, legato alla vista
  document.body.classList.toggle("composing", inChat);
  if (view !== "models") stopModelsPoll();
  // l'invio che crea una chat vale solo per l'apertura immediata di quella chat
  if (view !== "chat") sentNew = null;
  if (!inChat) {
    $("title").textContent = view === "models" ? tr("Modelli") : "OllaDesk";
    closeStream();
  }
}

function netError(msg) {
  $("net-error").textContent = msg || "";
  $("net-error").hidden = !msg;
}

class Unauthorized extends Error {}

async function api(path, options, timeout) {
  let res;
  const abort = new AbortController();
  const timer = timeout ? setTimeout(() => abort.abort(), timeout) : null;
  try {
    res = await fetch(path, {
      credentials: "same-origin", cache: "no-store", signal: abort.signal, ...options });
  } catch (e) {
    throw new Error(tr("PC non raggiungibile: OllaDesk è aperto e sulla stessa rete?"));
  }
  if (res.status === 401) throw new Unauthorized();
  let data = {};
  try { data = await res.json(); } catch (e) { /* corpo vuoto */ }
  clearTimeout(timer);   // il limite copre anche il corpo della risposta
  if (!res.ok) {
    const err = new Error(data.error || trf("errore {status}", { status: res.status }));
    err.status = res.status;
    throw err;
  }
  return data;
}

function post(path, body, timeout) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }, timeout);
}

function fmtTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const sameDay = d.toDateString() === new Date().toDateString();
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return sameDay ? time : d.toLocaleDateString([], { day: "numeric", month: "short" }) + " " + time;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function scrollToEnd() {
  window.scrollTo(0, document.body.scrollHeight);
}

// durante lo stream si scende solo se si era già in fondo: chi risale a
// rileggere non viene riportato giù a ogni aggiornamento
function nearEnd() {
  const doc = document.documentElement;
  return window.innerHeight + window.scrollY >= doc.scrollHeight - 40;
}

// ------------------------------------------------------------ abbinamento

async function pair(code) {
  $("pair-error").hidden = true;
  try {
    await post("/api/pair", { code });
    $("pair-code").value = "";
    route();
  } catch (e) {
    show("pair");
    $("pair-error").textContent = e.message;
    $("pair-error").hidden = false;
  }
}

$("pair-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  pair($("pair-code").value.trim());
});

// --------------------------------------------------------------- elenco

let listActive = null;     // conversazione che sta rispondendo (elenco)
let listTimer = null;
let listProject = "";      // progetto aperto nell'elenco ("" = elenco principale)
let listWanted = 0;        // aperture dell'elenco: vale solo l'ultima
let projectOf = {};        // conversazione → progetto, per il pallino sulla cartella
let projectRev = "";       // impostazioni del progetto mostrate nella chat nuova
let chatProject = "";      // progetto della conversazione aperta: lì torna ‹

const projectHash = (id) => (id ? "#/p/" + encodeURIComponent(id) : "");

function chatLink(c) {
  const a = el("a");
  a.href = "#/c/" + encodeURIComponent(c.id);
  a.dataset.id = c.id;
  const t = el("span", "t", c.title || tr("Conversazione"));
  t.prepend(el("span", "badge", "● "));
  a.append(t);
  a.append(el("span", "m", [c.model, fmtTime(c.updated)].filter(Boolean).join(" · ")));
  const li = el("li");
  li.append(a);
  return li;
}

function projectLink(p) {
  const a = el("a");
  a.href = projectHash(p.id);
  a.dataset.project = p.id;
  const t = el("span", "t", "📁 " + p.name);
  t.prepend(el("span", "badge", "● "));
  a.append(t, el("span", "m", String(p.count)));
  const li = el("li");
  li.append(a);
  return li;
}

function renderList(data) {
  const open = data.projects.find((p) => p.id === listProject);
  if (listProject && !open) {
    // progetto eliminato sul PC: le sue chat sono nell'elenco principale
    listProject = "";
    history.replaceState(null, "", location.pathname);
  }
  showListBar(open);
  projectOf = Object.fromEntries(data.chats.map((c) => [c.id, c.project]));
  // le archiviate in fondo, in un riquadro chiuso: fuori dall'elenco, non perse
  const main = data.chats.filter((c) => !c.archived && c.project === listProject);
  const archived = open ? [] : data.chats.filter((c) => c.archived);
  $("project-list").replaceChildren(...(open ? [] : data.projects.map(projectLink)));
  $("project-list").hidden = Boolean(open) || data.projects.length === 0;
  $("project-empty").hidden = !open || main.length > 0;
  $("chat-list").replaceChildren(...main.map(chatLink));
  $("archive-list").replaceChildren(...archived.map(chatLink));
  $("archive-sum").textContent = trf("🗄 Archivio ({n})", { n: archived.length });
  $("archive").hidden = archived.length === 0;
  $("list-empty").hidden = data.chats.length > 0 || data.projects.length > 0;
  listActive = data.active;
  markActive();
}

function markActive() {
  // pallino sulla conversazione che sta rispondendo (anche dal PC)
  for (const a of document.querySelectorAll("#chat-list a, #archive-list a")) {
    a.classList.toggle("active", a.dataset.id === listActive);
  }
  const project = (listActive && projectOf[listActive]) || null;
  for (const a of document.querySelectorAll("#project-list a")) {
    a.classList.toggle("active", a.dataset.project === project);
  }
}

// barra in alto dell'elenco: in un progetto il suo nome e ‹; lì ＋ crea la
// chat nel progetto
function showListBar(project) {
  $("title").textContent = project ? project.name : "OllaDesk";
  $("back").hidden = !project;
  $("models-btn").hidden = Boolean(project);
}

async function showList(project) {
  const here = viewNow;
  const want = ++listWanted;
  const data = await api("/api/chats");
  // aperta un'altra vista, o un altro elenco, prima della risposta
  if (here !== viewNow || want !== listWanted) return;
  listProject = project;
  show("list");
  renderList(data);
  openListStream(data.seq);
}

function openListStream(after) {
  if (stream) stream.close();
  const es = new EventSource("/api/events?after=" + after);
  stream = es;
  es.addEventListener("busy", (ev) => {
    if (stream !== es) return;
    const d = JSON.parse(ev.data);
    listActive = d.busy ? d.chat_id : null;
    markActive();
  });
  es.addEventListener("chats", () => {
    if (stream !== es) return;
    // più modifiche ravvicinate (salvataggi durante una risposta): un solo ricaricamento
    clearTimeout(listTimer);
    listTimer = setTimeout(async () => {
      if (stream !== es) return;
      try { renderList(await api("/api/chats")); } catch (e) { /* riprova al prossimo evento */ }
    }, 300);
  });
  es.onerror = () => {
    if (es.readyState === EventSource.CLOSED && stream === es) route();
  };
}

// ---------------------------------------------------------- messaggi

function setThinking(target, html) {
  // blocco «Pensiero» richiuso, come sul desktop (resta aperto se l'utente l'ha aperto)
  if (!html) return;
  if (!target.think) {
    target.think = el("details", "think");
    target.think.append(el("summary", "", tr("🧠 Pensiero")));
    target.thinkBody = el("div", "body");
    target.think.append(target.thinkBody);
    target.box.insertBefore(target.think, target.body);
  }
  target.thinkBody.innerHTML = html;
}

// chiamate dei tool della risposta (solo visualizzazione), richiuse come il
// pensiero; nomi, argomenti e risultati sono solo testo (mai innerHTML)
function setTools(target, calls) {
  if (!calls || !calls.length) {
    // fine di una risposta interrotta nel primo giro: niente «in corso…» fermo
    if (target.tools) { target.tools.remove(); target.tools = null; }
    return;
  }
  if (!target.tools) {
    target.tools = el("details", "tools");
    target.toolsHead = el("summary", "");
    target.toolsList = el("div", "list");
    target.tools.append(target.toolsHead, target.toolsList);
    target.box.insertBefore(target.tools, target.body);
  }
  const running = calls.find((c) => c.running);
  const waiting = calls.find((c) => c.waiting);
  target.toolsHead.textContent = waiting
    ? "🔧 " + trf("{name}: in attesa di conferma sul PC", { name: waiting.name })
    : running
      ? "🔧 " + trf("{name} in corso…", { name: running.name })
      : "🔧 " + trf("Strumenti usati ({n})", { n: calls.length });
  const rows = calls.map((c) => {
    const row = el("div", "call" + (c.error ? " error" : ""));
    const mark = c.running ? "…" : (c.outcome === "undone" ? "↶" : (c.error || c.outcome === "stopped" ? "✗" : "✓"));
    const outcome = c.outcome === "rejected" ? " — " + tr("rifiutata")
      : (c.outcome === "undone" ? " — " + tr("annullata")
        : (c.outcome === "stopped" ? " — " + tr("fermato") : ""));
    row.append(el("div", "head", mark + " " + c.name + "(" + (c.args || "") + ")" + outcome));
    if (c.result) row.append(el("pre", "result", c.result));
    return row;
  });
  target.toolsList.replaceChildren(...rows);
}

// lavoro su molte mail: avanzamento, alla fine il resoconto. Mittenti e
// oggetti li scrivono altri: solo testo (mai innerHTML)
function setJob(target, job) {
  if (!job) {
    if (target.job) { target.job.remove(); target.job = null; }
    return;
  }
  if (!target.job) {
    target.job = el("div", "job");
    target.body.after(target.job);
  }
  const parts = [el("div", "head", job.text)];
  if (job.rows && job.rows.length) {
    const d = el("details", "");
    const list = el("ul");
    for (const r of job.rows) list.append(el("li", "", r));
    d.append(el("summary", "", trf("Mail da ricontrollare ({n})", { n: job.rows.length })), list);
    parts.push(d);
  }
  target.job.replaceChildren(...parts);
}

function renderMessage(m) {
  const box = el("div", "msg " + m.role);
  if (m.notice && !m.text && !m.thinking_html && !m.tools && !m.job) {
    box.append(el("div", "note", m.notice));   // solo una nota di OllaDesk
    return box;
  }
  const chips = [];
  if (m.web) chips.push(tr("🌐 Ricerca web"));
  for (const a of m.attachments || []) chips.push("📎 " + a);
  if (chips.length) {
    const row = el("div", "chips");
    for (const c of chips) row.append(el("span", "chip", c));
    box.append(row);
  }
  const body = el("div", "body");
  body.innerHTML = m.html;
  box.append(body);
  const parts = { box, body };
  setThinking(parts, m.thinking_html);
  setTools(parts, m.tools);
  setJob(parts, m.job);
  addSources(box, m.sources);
  if (m.notice) box.append(el("div", "note", m.notice));   // perché è finita così
  addFoot(box, () => m.text, [fmtTime(m.ts), m.stats].filter(Boolean).join(" · "));
  return box;
}

// piè del messaggio: pulsante ⧉ a sinistra, ora e statistiche a destra
function addFoot(box, getText, meta) {
  const foot = el("div", "foot");
  const btn = el("button", "copy", "⧉");
  btn.type = "button";
  btn.title = tr("Copia il messaggio");
  btn.setAttribute("aria-label", tr("Copia il messaggio"));
  btn.onclick = () => copyMessage(getText() || "", btn);
  foot.append(btn, el("div", "meta", meta));
  box.append(foot);
}

// Su HTTP in LAN navigator.clipboard non esiste (serve un contesto sicuro):
// si prova execCommand, e se anche quello fallisce si mostra il testo già
// selezionato, da copiare con il menu del telefono.
async function copyMessage(text, btn) {
  if (!text) return;
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      ok = true;
    }
  } catch (e) { /* ripiego sotto */ }
  if (!ok) ok = legacyCopy(text);
  if (ok) {
    btn.textContent = "✓";
    setTimeout(() => { btn.textContent = "⧉"; }, 1500);
  } else {
    showSelectable(text);
  }
}

function legacyCopy(text) {
  const ta = el("textarea");
  ta.value = text;
  ta.readOnly = true;
  ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
  document.body.append(ta);
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}

function showSelectable(text) {
  const old = document.getElementById("copybox");
  if (old) old.remove();
  const wrap = el("div", "copybox");
  wrap.id = "copybox";
  const card = el("div", "card");
  card.append(el("p", "", tr("Copia automatica non disponibile: tieni premuto sul testo selezionato e scegli «Copia».")));
  const ta = el("textarea");
  ta.value = text;
  ta.readOnly = true;
  ta.rows = 8;
  const close = el("button", "", tr("Chiudi"));
  close.type = "button";
  close.onclick = () => wrap.remove();
  card.append(ta, close);
  wrap.append(card);
  document.body.append(wrap);
  ta.focus();
  ta.select();
  ta.setSelectionRange(0, text.length);
}

// fonti della ricerca web sotto la risposta: titoli e link arrivano dai
// motori di ricerca, quindi solo testo (mai innerHTML) e solo http/https
function addSources(box, sources) {
  const ok = (sources || []).filter((s) => /^https?:\/\//i.test(s.url));
  if (!ok.length) return;
  const d = el("details", "sources");
  d.append(el("summary", "", trf("🌐 Fonti ({n})", { n: ok.length })));
  const list = el("ol");
  for (const s of ok) {
    const li = el("li");
    li.value = s.n;
    const a = el("a", "", s.title);
    a.href = s.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    li.append(a, el("span", "host", " — " + s.host));
    list.append(li);
  }
  d.append(list);
  box.append(d);
}

function addNote(text, isError) {
  $("messages").append(el("div", "note" + (isError ? " error" : ""), text));
  scrollToEnd();
}

function startPending(status) {
  if (pending) return pending;
  const box = el("div", "msg assistant");
  const body = el("div", "body");
  body.append(el("span", "muted typing", status || ""));
  box.append(body);
  $("messages").append(box);
  pending = { box, body, think: null, thinkBody: null, tools: null, hasText: false, raw: "" };
  scrollToEnd();
  return pending;
}

function finishPending(d) {
  const p = pending;
  pending = null;
  if (!p) return;
  if (!p.hasText && d.outcome !== "done" && !d.kept) {
    p.box.remove();     // interrotta o fallita prima di ogni testo
  } else {
    if (!p.hasText) p.body.replaceChildren();   // via «sta pensando»
    setTools(p, d.tools || []);
    setJob(p, d.job);
    addSources(p.box, d.sources);
    addFoot(p.box, () => p.raw,
      [fmtTime(d.ts || Date.now() / 1000), d.stats].filter(Boolean).join(" · "));
  }
  if (d.outcome === "failed") {
    addNote((d.error || tr("errore")) +
      (d.replied ? "" : trf("\nVerifica sul PC che {server} sia avviato.", { server: d.server || "Ollama" })), true);
  }
}

// ------------------------------------------------------------- stream SSE

function closeStream() {
  viewNow++;
  if (stream) stream.close();
  stream = null;
  pending = null;
  activeHere = false;
}

function openStream(id, after, noticesAfter) {
  if (stream) stream.close();   // lo stato della vista (pending, activeHere) resta
  let url = "/api/chats/" + encodeURIComponent(id) + "/events?after=" + after;
  if (noticesAfter != null) url += "&notices_after=" + noticesAfter;
  const es = new EventSource(url);
  stream = es;
  const on = (kind, fn) => es.addEventListener(kind, (ev) => {
    if (stream === es) fn(JSON.parse(ev.data));
  });
  on("busy", (d) => {
    busy = d.busy;
    if (!busy) {
      answersEnded++;
      // elaborazione finita: di solito «done» è già arrivato, ma uno stop
      // durante la ricerca web non ha risposta e quindi niente «done»
      if (pending && !pending.hasText) { pending.box.remove(); pending = null; }
      activeHere = false;
    }
    updateComposer();
  });
  on("levels", refreshLevels);
  // altro server scelto sul PC: il modello di prima resta se c'è anche lì
  on("models", () => loadModels($("model").value).catch(() => {}));
  on("user", (m) => { $("messages").append(renderMessage(m)); scrollToEnd(); });
  on("search", () => {
    activeHere = true;
    startPending(tr("🌐 Ricerca web in corso"));
    updateComposer();
  });
  on("search_done", () => {
    if (pending && !pending.hasText) { pending.box.remove(); pending = null; }
  });
  on("start", () => { activeHere = true; startPending(); updateComposer(); });
  on("answer", (d) => {
    const follow = nearEnd();
    const p = startPending();
    p.body.innerHTML = d.html;
    p.raw = d.text || "";
    p.hasText = !!d.html;
    setThinking(p, d.thinking_html);
    setTools(p, d.tools);
    setJob(p, d.job);
    if (!p.hasText && d.thinking_html) {
      p.body.replaceChildren(el("span", "muted typing", tr("sta pensando")));
    }
    if (follow) scrollToEnd();
  });
  on("done", (d) => { finishPending(d); activeHere = false; updateComposer(); });
  on("notice", (d) => {
    // la copia della chat può contenere già l'avviso di una risposta finita
    const last = [...document.querySelectorAll("#messages > .msg")].pop();
    const saved = last && last.querySelector(".note");
    if (!saved || !saved.textContent.includes(d.text)) addNote(d.text);
  });
  // modifiche ai file annullate sul PC: la conversazione si ricarica
  on("undone", () => { if (currentId === id && !pending) showChat(id).catch(() => {}); });
  on("shared", () => { if (currentId === id) refreshShared(id); });
  let goneTimer = null;
  on("chats", () => {
    // la conversazione aperta è stata eliminata sul PC? (una nuova in
    // ricerca web non è ancora nell'elenco ma è quella attiva)
    clearTimeout(goneTimer);
    goneTimer = setTimeout(async () => {
      if (stream !== es || !currentId) return;
      try {
        const d = await api("/api/chats");
        const me = d.chats.find((c) => c.id === currentId);
        if (me) {
          $("title").textContent = me.title || tr("Conversazione");   // rinominata
          chatProject = me.project;            // spostata in un altro progetto
          setArchived(me.archived === true);   // archiviata o ripristinata dal PC
        } else if (d.active !== currentId) chatGone();
      } catch (e) { /* riprova al prossimo evento */ }
    }, 300);
  });
  es.onerror = () => {
    // 401 o server spento: EventSource non riprova da solo
    if (es.readyState === EventSource.CLOSED && stream === es) route();
  };
}

// ----------------------------------------------------------------- modelli

let modelsTimer = null;
let taskSeen = null;      // operazione vista in corso da questa pagina: fine da mostrare

function stopModelsPoll() {
  clearTimeout(modelsTimer);
  modelsTimer = null;
}

function fmtSize(n) {
  if (!n) return "";
  const gb = n / 1e9;
  return gb >= 1 ? gb.toFixed(1) + " GB" : Math.round(n / 1e6) + " MB";
}

function renderModels(info) {
  const ul = $("model-list");
  ul.replaceChildren();
  const taskBusy = !!info.task && info.task.state === "running";
  for (const m of info.models) {
    const row = el("li", "model-row");
    const text = el("div", "model-text");
    text.append(el("span", "t", m.name));
    const extra = [fmtSize(m.size), m.details.parameter_size, m.details.quantization_level]
      .filter(Boolean).join(" · ");
    if (extra) text.append(el("span", "m", extra));
    const del = el("button", "model-del", "🗑");
    del.type = "button";
    del.setAttribute("aria-label", trf("Elimina {name}", { name: m.name }));
    del.disabled = taskBusy || info.busy;
    del.title = info.busy ? tr("Il PC sta rispondendo") : tr("Elimina dal disco del PC");
    del.addEventListener("click", () => deleteModel(m.name));
    row.append(text, del);
    ul.append(row);
  }
  $("models-empty").hidden = info.models.length > 0;
  $("pull-btn").disabled = taskBusy;
  renderTask(info.task);
}

function renderTask(t) {
  const box = $("task");
  if (t && t.state === "running") taskSeen = "running";
  // l'esito si mostra solo se l'operazione è stata seguita da questa pagina
  // o è finita da poco (un minuto)
  const fresh = t && t.state !== "running" && (taskSeen === "running" ||
    (t.ended && Date.now() / 1000 - t.ended < 60));
  if (!t || (t.state !== "running" && !fresh)) { box.hidden = true; return; }
  box.hidden = false;
  box.classList.toggle("failed", t.state === "failed");
  const pull = t.op === "pull";
  const bar = $("task-bar");
  const cancel = $("task-cancel");
  if (t.state === "running") {
    $("task-text").textContent =
      trf(pull ? "Scaricamento di {name}" : "Eliminazione di {name}", { name: t.name }) +
      (t.pct != null ? " — " + t.pct + "%" : "…") +
      (t.pct == null && t.status ? " (" + t.status + ")" : "");
    bar.hidden = t.pct == null;
    if (t.pct != null) bar.value = t.pct;
    cancel.hidden = t.op !== "pull";
  } else {
    $("task-text").textContent = t.state === "done"
      ? trf(pull ? "✓ Scaricamento di {name} completato" : "✓ Eliminazione di {name} completata",
            { name: t.name })
      : trf(pull ? "⚠ Scaricamento di {name} non riuscito: {error}"
                 : "⚠ Eliminazione di {name} non riuscita: {error}", { name: t.name, error: t.error });
    bar.hidden = true;
    cancel.hidden = true;
  }
}

let wasRunning = false;
let tailPolls = 0;        // aggiornamenti ancora da fare dopo la fine di un'operazione

function modelsShown() {
  return !$("view-models").hidden;
}

async function refreshModels() {
  const info = await api("/api/models");
  // uscito dalla vista mentre la richiesta era in volo: niente nuovo giro
  if (!modelsShown()) return;
  renderModels(info);
  stopModelsPoll();
  const running = !!info.task && info.task.state === "running";
  if (running) {
    modelsTimer = setTimeout(pollModels, 1500);
  } else if (wasRunning) {
    // a operazione finita il PC sta ancora ricaricando l'elenco dei modelli:
    // un aggiornamento subito e uno poco dopo
    tailPolls = 1;
    modelsTimer = setTimeout(pollModels, 600);
  } else if (tailPolls > 0) {
    tailPolls--;
    modelsTimer = setTimeout(pollModels, 1500);
  }
  wasRunning = running;
}

async function pollModels() {
  try {
    await refreshModels();
  } catch (e) {
    if (e instanceof Unauthorized) { route(); return; }
    netError(e.message);
    if (modelsShown()) modelsTimer = setTimeout(pollModels, 4000);   // il PC può tornare raggiungibile
  }
}

async function showModels() {
  taskSeen = null;
  wasRunning = false;
  tailPolls = 0;
  show("models");
  await refreshModels();
}

async function modelAction(path, body) {
  netError("");
  try {
    await post(path, body);
  } catch (e) {
    if (e instanceof Unauthorized) { route(); return; }
    netError(e.message);
  }
  wasRunning = true;   // un'operazione veloce può finire prima del primo aggiornamento
  try { await refreshModels(); } catch (e) { netError(e.message); }
}

$("pull-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const name = $("pull-name").value.trim();
  if (!name) return;
  await modelAction("/api/models/pull", { name });
  $("pull-name").value = "";
});

function deleteModel(name) {
  if (!confirm(trf("Eliminare definitivamente «{name}» dal disco del PC?", { name }))) return;
  modelAction("/api/models/delete", { name });
}

$("task-cancel").addEventListener("click", () => modelAction("/api/models/cancel", {}));

// ---------------------------------------------------------- conversazione

async function loadModels(preferred) {
  const here = viewNow;
  const read = ++levelsRead;
  const info = await api("/api/models");
  if (here !== viewNow) return;   // nel frattempo si è aperta un'altra vista
  // solo i modelli che sanno chattare (niente embedding, decisionali, vocali…)
  info.models = info.models.filter((m) => m.chat !== false);
  const sel = $("model");
  sel.replaceChildren();
  for (const m of info.models) {
    const extra = [m.details.parameter_size, m.details.quantization_level].filter(Boolean).join(" · ");
    const opt = el("option", "", extra ? m.name + "  (" + extra + ")" : m.name);
    opt.value = m.name;
    sel.append(opt);
  }
  haveModels = info.models.length > 0;
  if (!haveModels) {
    const opt = el("option", "", info.online ? tr("— nessun modello —") : trf("— {server} non raggiungibile —", { server: info.server || "Ollama" }));
    sel.append(opt);
  }
  const names = info.models.map((m) => m.name);
  for (const want of [preferred, store("olladesk.model")]) {
    if (want && names.includes(want)) { sel.value = want; break; }
  }
  showLevels(read, info);
  const think = store("olladesk.think");
  setThink(think === null ? info.thinking : think === "1");
  busy = info.busy;
  updateComposer();
}

function setThink(on) {
  $("think").setAttribute("aria-pressed", on ? "true" : "false");
  $("think").title = on ? tr("Ragionamento attivo") : tr("Ragionamento spento");
  renderLevels();
}

function thinkOn() {
  return $("think").getAttribute("aria-pressed") === "true";
}

// un livello che non conosciamo resta come lo dichiara Ollama
function levelName(level) {
  const names = {
    minimal: tr("Minimo"), low: tr("Basso"), medium: tr("Medio"),
    high: tr("Alto"), xhigh: tr("Molto alto"), max: tr("Massimo"),
  };
  return Object.hasOwn(names, level) ? names[level] : level;
}

// livelli del modello scelto, come il menu accanto a 🧠 sul PC: la scelta è
// la stessa, salvata sul PC per modello
function renderLevels() {
  const model = $("model").value;
  const info = thinking[model] || null;
  const levels = info ? info.levels : [];
  const sel = $("level");
  sel.replaceChildren();
  if (levels.length) {
    const first = el("option", "", info.default
      ? trf("Predefinito ({name})", { name: levelName(info.default) }) : tr("Predefinito del modello"));
    first.value = "";
    sel.append(first);
    for (const level of levels) {
      const opt = el("option", "", levelName(level));
      opt.value = level;
      sel.append(opt);
    }
    const wanted = levelWanted.get(model);
    sel.value = wanted ? wanted.level : info.level;
  }
  sel.hidden = !levels.length;
  $("think-note").hidden = thinkOn() || !info || info.can_stop;
}

// livelli letti dal PC: solo se la lettura è partita dopo quella mostrata
function showLevels(read, info) {
  if (read <= levelsShown) return;
  levelsShown = read;
  thinking = Object.fromEntries(info.models.map((m) => [m.name, m.thinking]));
}

// livelli cambiati sul PC: si aggiornano senza toccare il modello scelto qui
async function refreshLevels() {
  const read = ++levelsRead;
  try {
    showLevels(read, await api("/api/models"));
    renderLevels();
  } catch (e) { /* restano quelli di prima */ }
}

$("model").addEventListener("change", renderLevels);

function switchThink(on) {
  setThink(on);
  store("olladesk.think", on ? "1" : "0");
}

// salva una scelta del livello; false se il PC non l'ha accettata
async function saveLevel(model, wanted) {
  let error = null;
  try {
    await post("/api/think-level", { model, level: wanted.level }, SAVE_TIMEOUT);
    if (thinking[model]) thinking[model].level = wanted.level;
  } catch (e) { error = e; }
  // le letture partite prima di questa risposta possono avere il livello vecchio
  levelsShown = levelsRead;
  // con un'altra scelta in coda il menu continua a mostrare quella
  if (levelWanted.get(model) === wanted) levelWanted.delete(model);
  if (error) {
    // 🧠 acceso solo da questa scelta: torna spento, se nessuno l'ha più toccato
    if (wanted.lit && wanted.touch === thinkTouch) switchThink(false);
    if (error instanceof Unauthorized) { route(); return false; }
    addNote(error.message, true);
  }
  renderLevels();
  refreshLevels();   // il livello vero, anche se intanto è cambiato sul PC
  return !error;
}

$("level").addEventListener("change", () => {
  const model = $("model").value;
  // come sul PC: scegliere un livello accende il ragionamento
  const wanted = { level: $("level").value, lit: !thinkOn(), touch: ++thinkTouch };
  levelWanted.set(model, wanted);
  if (wanted.lit) switchThink(true);
  wanted.saved = levelQueue.then(() => saveLevel(model, wanted));
  levelQueue = wanted.saved;
});

$("think").addEventListener("click", () => {
  thinkTouch++;
  switchThink(!thinkOn());
});

// ricerca web: come sul PC resta accesa fra un messaggio e l'altro, ma non
// viene ricordata: a ogni apertura della pagina riparte spenta, perché la
// domanda andrebbe a un servizio esterno
function setWeb(on) {
  $("web").setAttribute("aria-pressed", on ? "true" : "false");
  $("web").title = on ? tr("Ricerca web attiva") : tr("Ricerca web spenta");
  $("web-note").hidden = !on;
  document.body.classList.toggle("web-on", on);
}

function webOn() {
  return $("web").getAttribute("aria-pressed") === "true";
}

$("web").addEventListener("click", () => setWeb(!webOn()));

function updateComposer() {
  const btn = $("send");
  if (activeHere) {
    btn.textContent = "■";
    btn.setAttribute("aria-label", tr("Interrompi"));
    btn.disabled = false;
  } else {
    btn.textContent = "➤";
    btn.setAttribute("aria-label", tr("Invia"));
    btn.disabled = busy || !haveModels || sendingIn === viewNow || atts.some((a) => a.state === "uploading");
  }
  $("level").disabled = sendingIn === viewNow;   // l'invio aspetta il livello scelto
  $("busy-note").hidden = !(busy && !activeHere);
}

// cartelle e file condivisi nella chat: solo da vedere, si tolgono dal PC
function renderShared(chat) {
  const box = $("shared");
  const items = (chat && chat.shared) || [];
  const mail = Boolean(chat && chat.mail_on);
  const cal = Boolean(chat && chat.calendar_on);
  // chat nuova di un progetto: si vede anche il livello, prima di inviare
  const level = chat && { read: tr("Solo lettura"), write: tr("Scrivere file") }[chat.tools];
  if (!items.length && !mail && !cal && !level) { box.replaceChildren(); box.hidden = true; return; }
  const head = el("span", "", chat.warnings ? tr("Dal progetto:") : tr("Condivisi in questa chat:"));
  const chips = items.map((s) => el("span", "chip", (s.dir ? "📁 " : "📄 ") + s.name + (s.dir ? "/" : "")));
  if (level) chips.push(el("span", "chip", "🔧 " + level));
  if (mail) {
    // ✉ acceso sul PC: la posta non dipende dai 🔧, il chip non si attenua
    const box = chat.mailbox || "";
    const chip = el("span", "chip mail", "✉ " + (box ? box : tr("Posta")));
    chip.title = (box ? trf("Casella: {name}", { name: box }) + "\n" : "")
      + tr("Il modello può cercare e leggere le tue mail; bozze e «letto» si confermano sul PC. Si cambia dal PC.");
    chips.push(chip);
  }
  if (cal) {
    const chip = el("span", "chip calendar", "📅 " + tr("Calendario"));
    chip.title = tr("Il modello può leggere i tuoi appuntamenti; aggiunte e cancellazioni si confermano sul PC. Si cambia dal PC.");
    chips.push(chip);
  }
  box.replaceChildren(head, ...chips);
  box.classList.toggle("off", !chat.tools_on);
  box.title = chat.tools_on
    ? tr("Il modello può cercare e leggere qui con i 🔧 in ogni messaggio della chat.")
    : tr("Con i 🔧 spenti il modello non rilegge queste voci: le ha viste solo nel messaggio in cui le hai allegate.");
  box.hidden = false;
}

async function refreshShared(id) {
  try {
    const chat = await api("/api/chats/" + encodeURIComponent(id));
    if (currentId === id) renderShared(chat);
  } catch (e) { /* resta la riga di prima */ }
}

async function showChat(id) {
  closeStream();
  clearAtts();
  const here = viewNow;
  const [chat] = await Promise.all([
    api("/api/chats/" + encodeURIComponent(id)),
    loadModels(null),
  ]);
  if (here !== viewNow) return;   // aperta un'altra vista prima della risposta
  viewNow++;            // un invio partito durante il caricamento è della chat di prima
  activeHere = false;
  currentId = id;
  $("title").textContent = chat.title || tr("Conversazione");
  chatProject = chat.project;
  setArchived(chat.archived === true);
  $("chat-model").textContent = chat.model || "";
  $("messages").replaceChildren(...chat.messages.map(renderMessage));
  renderShared(chat);
  if (chat.model && [...$("model").options].some((o) => o.value === chat.model)) {
    $("model").value = chat.model;
    renderLevels();
  }
  show("chat");
  $("chat-menu").hidden = false;   // solo per le chat già salvate
  if (chat.state) {
    activeHere = true;
    startPending(chat.state === "search" ? tr("🌐 Ricerca web in corso") : "");
  }
  updateComposer();
  retryModels(chat.model);
  // chat appena creata da qui: gli avvisi dell'invio non sono nella copia
  const na = sentNew && sentNew.id === id ? sentNew.after : null;
  sentNew = null;
  openStream(id, chat.seq, na);
  scrollToEnd();
}

async function showNewChat(projectId) {
  closeStream();
  clearAtts();
  const here = viewNow;
  // progetto eliminato intanto: la chat nasce nell'elenco generale
  const start = projectId
    ? api("/api/projects/" + encodeURIComponent(projectId) + "/start").catch((e) => {
      if (e.status === 404) return null;
      throw e;
    })
    : null;
  const [project] = await Promise.all([start, loadModels(null)]);
  if (here !== viewNow) return;
  viewNow++;
  activeHere = false;
  currentId = null;
  chatProject = project ? project.id : "";
  projectRev = project ? project.rev : "";
  $("title").textContent = tr("Nuova conversazione");
  $("chat-model").textContent = project ? "📁 " + project.name : "";
  $("messages").replaceChildren();
  for (const w of project ? project.warnings : []) addNote("⚠ " + w);
  if (project && [...$("model").options].some((o) => o.value === project.model)) {
    $("model").value = project.model;
    renderLevels();
  }
  renderShared(project);
  show("chat");
  updateComposer();
  $("input").focus();
  retryModels(project && project.model);
}

// il PC può non avere ancora l'elenco (OllaDesk o Ollama appena avviati):
// senza riprovare, Invia resterebbe spento fino alla riapertura della pagina
function retryModels(preferred) {
  const here = viewNow;
  if (haveModels) return;
  setTimeout(async () => {
    if (here !== viewNow) return;
    try { await loadModels(preferred); } catch (e) { /* si riprova */ }
    if (here === viewNow) retryModels(preferred);
  }, 4000);
}

// impostazioni del progetto cambiate sul PC con la chat nuova già aperta: si
// mostra che cosa è condiviso adesso, poi si preme di nuovo Invia
async function refreshProject(id, here) {
  const project = await api("/api/projects/" + encodeURIComponent(id) + "/start").catch(() => null);
  if (!project || here !== viewNow || project.rev === projectRev) return;
  projectRev = project.rev;
  for (const w of project.warnings) addNote("⚠ " + w);
  renderShared(project);
}

async function send() {
  if (activeHere) {
    if (currentId) {
      try { await post("/api/stop", { chat_id: currentId }); } catch (e) { addNote(e.message, true); }
    }
    return;
  }
  const text = $("input").value.trim();
  const ids = atts.filter((a) => a.state === "ready").map((a) => a.id);
  if ((!text && !ids.length) || $("send").disabled) return;
  // tutto com'è al tocco su Invia: durante le attese si può aprire un'altra
  // conversazione, e il messaggio resta di questa
  const here = viewNow;
  const chatId = currentId;
  const project = chatProject;
  const model = $("model").value;
  const web = webOn();
  const think = thinkOn();
  const ended = answersEnded;
  sendingIn = here;
  updateComposer();
  try {
    const wanted = levelWanted.get(model);
    // livello non salvato: l'avviso c'è già, e il testo resta da inviare
    if (wanted && !(await wanted.saved)) return;
    const res = await post("/api/send", { chat_id: chatId, text, model, think, web, project,
      project_rev: chatId === null ? projectRev : "", attachments: ids });
    // quello che si è scritto intanto (anche in un'altra chat) non si tocca
    if ($("input").value.trim() === text) {
      $("input").value = "";
      autosize();
    }
    // il modello preso da un progetto non diventa quello delle altre chat
    if (!project) store("olladesk.model", model);
    if (here !== viewNow) return;
    clearAtts();   // il PC li ha presi in carico
    if (chatId === null) {
      // conversazione nuova: la vista si apre sull'id assegnato dal PC
      sentNew = { id: res.chat_id, after: res.after };
      location.hash = "#/c/" + encodeURIComponent(res.chat_id);
    } else if (ended === answersEnded) {
      activeHere = true;   // gli eventi arrivano dallo stream già aperto
    }
  } catch (e) {
    if (e instanceof Unauthorized) { route(); return; }
    if (e.status === 404 && here === viewNow) { chatGone(); return; }
    if (here === viewNow && e.status === 409 && chatId === null && project) await refreshProject(project, here);
    addNote(e.message, true);
  } finally {
    if (sendingIn === here) sendingIn = null;
    updateComposer();
  }
}

// ----------------------------------------------------------------- allegati

async function prepareFile(file) {
  // foto: lato lungo ridotto a MAX_SIDE e JPEG, così il caricamento è
  // leggero; anche i formati che il PC non conosce (es. HEIC) diventano JPEG
  const isImage = file.type.startsWith("image/") && file.type !== "image/gif";
  const known = /\.(png|jpe?g)$/i.test(file.name);
  if (isImage) {
    try {
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
      if (scale < 1 || !known || file.size > 2 * 1024 * 1024) {
        const c = document.createElement("canvas");
        c.width = Math.round(bmp.width * scale);
        c.height = Math.round(bmp.height * scale);
        c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
        const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.85));
        if (blob) return { blob, name: file.name.replace(/\.[^.]*$/, "") + ".jpg" };
      }
    } catch (e) { /* non decodificabile qui: si carica com'è */ }
  }
  return { blob: file, name: file.name };
}

function renderAtts() {
  const box = $("atts");
  box.replaceChildren(...atts.map((a) => a.chip));
  box.hidden = atts.length === 0;
  updateComposer();
}

function clearAtts() {
  atts = [];
  renderAtts();
}

async function addFile(file) {
  const entry = { name: file.name, state: "uploading", id: null, chip: el("span", "chip") };
  const label = el("span", "", "📎 " + file.name + " …");
  const remove = el("button", "chip-x", "✕");
  remove.type = "button";
  remove.setAttribute("aria-label", trf("Togli {name}", { name: file.name }));
  remove.addEventListener("click", () => {
    atts = atts.filter((a) => a !== entry);
    renderAtts();
  });
  entry.chip.append(label, remove);
  atts.push(entry);
  renderAtts();
  try {
    const { blob, name } = await prepareFile(file);
    const meta = await api("/api/upload?name=" + encodeURIComponent(name), {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: blob,
    });
    entry.id = meta.id;
    entry.state = "ready";
    label.textContent = (meta.kind === "image" ? "🖼 " : "📎 ") + meta.name;
  } catch (e) {
    if (e instanceof Unauthorized) { route(); return; }
    entry.state = "error";
    label.textContent = "⚠ " + file.name;
    entry.chip.title = e.message;
    addNote(file.name + ": " + e.message, true);
  }
  renderAtts();
}

$("attach").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", () => {
  for (const f of $("file").files) addFile(f);
  $("file").value = "";   // lo stesso file si può riscegliere
});

function autosize() {
  const t = $("input");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 160) + "px";
}

async function chatGone() {
  // senza hashchange: route() mostra l'elenco, poi resta visibile l'avviso
  history.replaceState(null, "", location.pathname);
  await route();
  netError(tr("La conversazione è stata eliminata sul PC."));
}

// i link delle risposte si aprono in una nuova scheda: la pagina resta qui
$("messages").addEventListener("click", (ev) => {
  const a = ev.target.closest(".body a[href]");
  if (!a) return;
  ev.preventDefault();
  window.open(a.href, "_blank", "noopener");
});

$("composer").addEventListener("submit", (ev) => { ev.preventDefault(); send(); });
$("input").addEventListener("input", autosize);
$("input").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); send(); }
});

// ----------------------------------------------------------------- router

async function route() {
  netError("");
  // QR code: indirizzo del PC + #pair=123456. Il codice sta nel frammento,
  // che il browser non invia al server, e sparisce subito dalla barra
  const qr = location.hash.match(/^#pair=(\d{6})$/);
  if (qr) {
    history.replaceState(null, "", location.pathname);
    await pair(qr[1]);
    return;
  }
  const m = location.hash.match(/^#\/c\/(.+)$/);
  const p = location.hash.match(/^#\/p\/(.+)$/);
  const n = location.hash.match(/^#\/new(?:\/(.+))?$/);
  try {
    if (m) await showChat(decodeURIComponent(m[1]));
    else if (n) await showNewChat(n[1] ? decodeURIComponent(n[1]) : "");
    else if (location.hash === "#/models") await showModels();
    else await showList(p ? decodeURIComponent(p[1]) : "");
  } catch (e) {
    if (e instanceof Unauthorized) {
      show("pair");
      $("pair-code").focus();
    } else {
      netError(e.message);
      if (!$("view-loading").hidden) show("list");
    }
  }
}

// ------------------------------------------------------ rinomina, elimina

function closeMenu() {
  $("menu").hidden = true;
  $("chat-menu").setAttribute("aria-expanded", "false");
}

$("chat-menu").addEventListener("click", (ev) => {
  ev.stopPropagation();
  const open = $("menu").hidden;
  $("menu").hidden = !open;
  $("chat-menu").setAttribute("aria-expanded", open ? "true" : "false");
});
document.addEventListener("click", (ev) => {
  if (!$("menu").hidden && !$("menu").contains(ev.target)) closeMenu();
});

$("m-rename").addEventListener("click", async () => {
  closeMenu();
  const title = prompt(tr("Nuovo titolo della conversazione:"), $("title").textContent);
  if (title === null || !title.trim() || !currentId) return;
  try {
    await post("/api/rename", { chat_id: currentId, title: title.trim() });
    $("title").textContent = title.trim();
  } catch (e) {
    if (e.status === 404) chatGone(); else addNote(e.message, true);
  }
});

let currentArchived = false;

function setArchived(archived) {
  currentArchived = archived;
  $("m-archive").textContent = archived ? tr("↩ Ripristina") : tr("🗄 Archivia");
}

$("m-archive").addEventListener("click", async () => {
  closeMenu();
  if (!currentId) return;
  try {
    await post("/api/archive", { chat_id: currentId, archived: !currentArchived });
    setArchived(!currentArchived);
  } catch (e) {
    if (e.status === 404) chatGone(); else addNote(e.message, true);
  }
});

$("m-delete").addEventListener("click", async () => {
  closeMenu();
  if (!currentId) return;
  const what = activeHere ? tr(" La risposta in corso verrà interrotta.") : "";
  if (!confirm(tr("Eliminare questa conversazione anche dal PC?") + what)) return;
  try {
    await post("/api/delete", { chat_id: currentId });
  } catch (e) {
    if (e.status !== 404) { addNote(e.message, true); return; }
  }
  history.replaceState(null, "", location.pathname + projectHash(chatProject));
  route();
});

$("back").addEventListener("click", () => { location.hash = inChat ? projectHash(chatProject) : ""; });
$("models-btn").addEventListener("click", () => { location.hash = "#/models"; });
$("new-chat").addEventListener("click", () => {
  location.hash = "#/new" + (listProject ? "/" + encodeURIComponent(listProject) : "");
});
$("refresh").addEventListener("click", route);
window.addEventListener("hashchange", route);

// tastiera virtuale: il compositore è fisso in fondo alla pagina. Con
// «interactive-widget=resizes-content» (meta viewport, Chrome per Android)
// la tastiera restringe la pagina e basta; dove il meta non vale (Safari,
// Chrome vecchi) la tastiera copre solo la parte visibile, e chiudendola il
// compositore poteva restare fuori vista. Qui lo si tiene sopra la parte
// della pagina davvero visibile, e chiusa la tastiera si torna a posto
function fitKeyboard() {
  const vv = window.visualViewport;
  if (!vv) return;
  const covered = Math.max(0, Math.round(window.innerHeight - vv.height - vv.offsetTop));
  document.documentElement.style.setProperty("--keyboard", covered + "px");
}
if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", fitKeyboard);
  window.visualViewport.addEventListener("scroll", fitKeyboard);
}
$("input").addEventListener("blur", () => setTimeout(fitKeyboard, 300));
loadStrings().then(route);
