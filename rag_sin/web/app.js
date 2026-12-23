"use strict";

const STORAGE_KEY = "rag-sin-chat-history-v1";
const ACTIVE_PREFIX = "rag-sin-active-";
const LOCK_KEY = "rag-sin-chat-lock";
const ACTIVE_TTL_MS = 180000;
const MAX_CHATS = 30;
const MAX_TITLE = 52;

const appShell = document.querySelector("#app");
const sidebar = document.querySelector("#sidebar");
const scrim = document.querySelector("#scrim");
const menuToggle = document.querySelector("#menu-toggle");
const newChatButton = document.querySelector("#new-chat");
const historyList = document.querySelector("#history");
const historyEmpty = document.querySelector("#history-empty");
const historyCount = document.querySelector("#history-count");
const chatTitle = document.querySelector("#chat-title");
const threadWrap = document.querySelector("#thread-wrap");
const emptyState = document.querySelector("#empty-state");
const thread = document.querySelector("#thread");
const form = document.querySelector("#query");
const question = document.querySelector("#question");
const submit = document.querySelector("#submit");
const submitLabel = submit.querySelector(".submit-label");
const charCount = document.querySelector("#char-count");
const MAX_QUESTION = question.maxLength > 0 ? question.maxLength : 2000;

const state = { chats: [], activeId: null, pending: false };
const activePending = new Set();
let leaseTimer = null;
let dirtyMemory = false;
const seenStoredIds = new Set();
const localMessageEdits = new Set();
const pendingDeletions = new Set();

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function timeLabel(timestamp) {
  try {
    return new Date(timestamp).toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit", hour12: false });
  } catch {
    return "";
  }
}

function truncate(text, max) {
  const clean = String(text || "").replace(/\s+/g, " ").trim();
  return clean.length > max ? clean.slice(0, max - 1).trimEnd() + "…" : clean;
}

function newId() {
  return "chat-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7);
}

function newMessageId() {
  return "msg-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7);
}

function readActiveRequests() {
  const current = {};
  try {
    const now = Date.now();
    const keys = [];
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index);
      if (key && key.startsWith(ACTIVE_PREFIX)) keys.push(key);
    }
    for (const key of keys) {
      const expires = Number(window.localStorage.getItem(key));
      if (Number.isFinite(expires) && expires > now) current[key.slice(ACTIVE_PREFIX.length)] = expires;
    }
  } catch {
    return {};
  }
  return current;
}

function markActive(messageId) {
  activePending.add(messageId);
  try {
    window.localStorage.setItem(ACTIVE_PREFIX + messageId, String(Date.now() + ACTIVE_TTL_MS));
  } catch {
    /* Sin almacenamiento local: la consulta activa vive solo en esta pestaña. */
  }
}

function unmarkActive(messageId) {
  activePending.delete(messageId);
  try {
    window.localStorage.removeItem(ACTIVE_PREFIX + messageId);
  } catch {
    /* Sin almacenamiento local: nada que limpiar. */
  }
}

function interruptedMessage(message) {
  return {
    id: message.id,
    role: "assistant",
    error: "La consulta se interrumpió antes de terminar. Volvé a intentarlo.",
    ts: typeof message.ts === "number" ? message.ts : Date.now(),
  };
}

function normalizeChats(parsed, recoverPending) {
  if (!Array.isArray(parsed)) return [];
  const active = recoverPending ? readActiveRequests() : {};
  return parsed
    .filter(chat => chat && typeof chat.id === "string" && Array.isArray(chat.messages))
    .map(chat => ({
      id: chat.id,
      title: typeof chat.title === "string" && chat.title.trim() ? chat.title : "Nueva consulta",
      createdAt: typeof chat.createdAt === "number" ? chat.createdAt : 0,
      messages: chat.messages
        .filter(message => message && (message.role === "user" || message.role === "assistant"))
        .map((message, index) => {
          const id = typeof message.id === "string" && message.id ? message.id : "legacy-" + chat.id + "-" + index;
          const normalized = { ...message, id };
          if (recoverPending && normalized.role === "assistant" && normalized.pending && !active[id]) {
            return interruptedMessage(normalized);
          }
          return normalized;
        }),
    }))
    .slice(0, MAX_CHATS);
}

function readStoredChats(recoverPending) {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    return normalizeChats(JSON.parse(raw), recoverPending);
  } catch {
    return null;
  }
}

function writeStoredChats(chats) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
    return true;
  } catch {
    return false;
  }
}

function rememberStoredChats(chats) {
  for (const chat of chats) seenStoredIds.add(chat.id);
}

function mergeStoredAndMemory(storedChat, memoryChat) {
  const byId = new Map(storedChat.messages.map(message => [message.id, message]));
  const order = storedChat.messages.map(message => message.id);
  for (const message of memoryChat.messages) {
    if (!localMessageEdits.has(message.id)) continue;
    if (!byId.has(message.id)) order.push(message.id);
    byId.set(message.id, message);
  }
  return {
    id: storedChat.id,
    title: storedChat.title && storedChat.title !== "Nueva consulta" ? storedChat.title : memoryChat.title || storedChat.title,
    createdAt: Math.max(storedChat.createdAt || 0, memoryChat.createdAt || 0),
    messages: order.map(id => byId.get(id)).filter(Boolean),
  };
}

function reconcileDirtyChats(stored) {
  const storedById = new Map(stored.map(chat => [chat.id, chat]));
  const memoryById = new Map(state.chats.map(chat => [chat.id, chat]));
  const merged = [];
  for (const memoryChat of state.chats) {
    const storedChat = storedById.get(memoryChat.id);
    if (storedChat) {
      merged.push(mergeStoredAndMemory(storedChat, memoryChat));
    } else if (!seenStoredIds.has(memoryChat.id)) {
      merged.push(memoryChat);
    }
  }
  for (const storedChat of stored) {
    if (!memoryById.has(storedChat.id) && !pendingDeletions.has(storedChat.id)) merged.push(storedChat);
  }
  merged.sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0));
  return merged;
}

function applyCommit(mutator) {
  const stored = readStoredChats(true);
  if (stored) rememberStoredChats(stored);
  let base;
  if (dirtyMemory) {
    base = stored ? reconcileDirtyChats(stored) : state.chats.slice();
  } else {
    base = stored || state.chats.slice();
  }
  const next = mutator(base).slice(0, MAX_CHATS);
  if (writeStoredChats(next)) {
    rememberStoredChats(next);
    dirtyMemory = false;
    localMessageEdits.clear();
    pendingDeletions.clear();
  } else {
    dirtyMemory = true;
    if (stored) {
      const storedBase = stored.filter(chat => !pendingDeletions.has(chat.id));
      const storedNext = mutator(storedBase).slice(0, MAX_CHATS);
      if (writeStoredChats(storedNext)) {
        rememberStoredChats(storedNext);
        pendingDeletions.clear();
      }
    }
  }
  state.chats = next;
  if (state.activeId && !state.chats.some(chat => chat.id === state.activeId)) {
    state.activeId = null;
  }
  return state.chats;
}

function wait(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function acquireStorageLock(task) {
  const token = newId() + "-" + Math.random().toString(36).slice(2, 7);
  const deadline = Date.now() + 2000;
  while (true) {
    let held = null;
    try {
      const raw = window.localStorage.getItem(LOCK_KEY);
      held = raw ? JSON.parse(raw) : null;
    } catch {
      return task();
    }
    const now = Date.now();
    if (!held || typeof held.expires !== "number" || held.expires <= now) {
      try {
        window.localStorage.setItem(LOCK_KEY, JSON.stringify({ token, expires: now + 1500 }));
      } catch {
        return task();
      }
      let check = null;
      try {
        const raw = window.localStorage.getItem(LOCK_KEY);
        check = raw ? JSON.parse(raw) : null;
      } catch {
        return task();
      }
      if (check && check.token === token) {
        try {
          return task();
        } finally {
          try {
            const raw = window.localStorage.getItem(LOCK_KEY);
            const current = raw ? JSON.parse(raw) : null;
            if (current && current.token === token) window.localStorage.removeItem(LOCK_KEY);
          } catch {
            /* Sin almacenamiento local: nada que liberar. */
          }
        }
      }
    }
    if (Date.now() >= deadline) return task();
    await wait(20);
  }
}

async function commitChats(mutator) {
  if (navigator.locks && typeof navigator.locks.request === "function") {
    return navigator.locks.request("rag-sin-chat-history", () => applyCommit(mutator));
  }
  return acquireStorageLock(() => applyCommit(mutator));
}

async function persistQuestion(chat, userMessage, pendingMessage) {
  await commitChats(chats => {
    let target = chats.find(existing => existing.id === chat.id);
    if (!target) {
      target = { id: chat.id, title: chat.title || "Nueva consulta", createdAt: chat.createdAt || Date.now(), messages: [] };
      chats.unshift(target);
    } else if (target.messages.length === 0 && chat.title) {
      target.title = chat.title;
    }
    for (const message of [userMessage, pendingMessage]) {
      if (!target.messages.some(existing => existing.id === message.id)) target.messages.push(message);
    }
    return chats;
  });
  state.activeId = chat.id;
}

async function persistResolvedMessage(chatId, pendingId, finalMessage) {
  await commitChats(chats => {
    const target = chats.find(existing => existing.id === chatId);
    if (!target) return chats;
    const index = target.messages.findIndex(message => message.id === pendingId);
    if (index >= 0) target.messages[index] = finalMessage;
    return chats;
  });
}

function refreshChatsFromStorage() {
  const stored = readStoredChats(true);
  if (!stored) return;
  rememberStoredChats(stored);
  state.chats = dirtyMemory ? reconcileDirtyChats(stored) : stored;
  if (state.activeId && !state.chats.some(chat => chat.id === state.activeId)) {
    state.activeId = null;
  }
}

function scheduleLeaseExpiry() {
  if (leaseTimer) {
    clearTimeout(leaseTimer);
    leaseTimer = null;
  }
  if (state.pending) return;
  const expiries = Object.values(readActiveRequests());
  if (!expiries.length) return;
  const delay = Math.max(0, Math.min(...expiries) - Date.now()) + 50;
  leaseTimer = setTimeout(() => {
    leaseTimer = null;
    if (state.pending) return;
    refreshChatsFromStorage();
    renderHistory();
    renderThread();
    scheduleLeaseExpiry();
  }, delay);
}

function activeChat() {
  return state.chats.find(chat => chat.id === state.activeId) || null;
}

function ensureChat() {
  const current = activeChat();
  if (current) return current;
  const chat = {
    id: newId(),
    title: "Nueva consulta",
    createdAt: Date.now(),
    messages: [],
  };
  state.activeId = chat.id;
  return chat;
}

function sourceLink(url, label) {
  try {
    const target = new URL(url);
    if (!["http:", "https:"].includes(target.protocol)) throw new Error();
    const link = element("a", label);
    link.href = target.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  } catch {
    return element("span", label);
  }
}

function resultStatus(result) {
  const fuera = result.tipo === "fuera_de_alcance";
  const labels = { completa: "Respuesta completa", parcial: "Respuesta parcial", abstencion: "Evidencia insuficiente" };
  return {
    label: fuera ? "Fuera de alcance" : labels[result.estado] || "Resultado",
    className: fuera ? "fuera_de_alcance" : result.estado || "error",
    footnote: fuera
      ? "Consulta fuera del alcance de la normativa indexada."
      : "Respuesta generada a partir del índice del SIN. Verificá el original antes de citar.",
  };
}

function citationView(citation, index) {
  const card = element("div", null, "citation");
  const top = element("div", null, "citation-top");
  top.append(element("span", "Fuente " + String(index).padStart(2, "0"), "citation-index"));
  const norma = citation.norma || "Norma";
  const pagina = citation.pagina_pdf === undefined || citation.pagina_pdf === null ? "—" : citation.pagina_pdf;
  top.append(sourceLink(citation.url, norma + " · PDF, página " + pagina));
  card.append(top);
  card.append(element("small", citation.articulo ? "Artículo " + citation.articulo : "Fuente documental"));
  if (citation.fragmento) {
    const details = element("details");
    details.append(element("summary", "Ver pasaje citado"), element("blockquote", citation.fragmento));
    card.append(details);
  }
  return card;
}

function assistantShell(badge, badgeClass, timestamp) {
  const wrap = element("div", null, "msg msg-assistant");
  const head = element("div", null, "assistant-head");
  head.append(
    element("span", "RAG-SIN", "assistant-name"),
    element("span", badge, "badge" + (badgeClass ? " " + badgeClass : ""))
  );
  if (timestamp) head.append(element("span", timeLabel(timestamp), "msg-meta"));
  const card = element("div", null, "assistant-card");
  wrap.append(head, card);
  return { wrap, card };
}

function renderResult(result, timestamp) {
  const status = resultStatus(result);
  const { wrap, card } = assistantShell(status.label, status.className, timestamp);

  if (result.mensaje) {
    const message = result.tipo === "inventario" ? String(result.mensaje).split("\n\n")[0] : result.mensaje;
    card.append(element("p", message, "message"));
  }

  const claims = Array.isArray(result.afirmaciones) ? result.afirmaciones : [];
  for (const claim of claims) {
    const block = element("article", null, "claim");
    if (claim && claim.texto) block.append(element("p", claim.texto));
    const citations = Array.isArray(claim && claim.citas) ? claim.citas : [];
    if (citations.length) {
      const sources = element("div", null, "sources");
      citations.forEach((citation, index) => sources.append(citationView(citation || {}, index + 1)));
      block.append(sources);
    }
    card.append(block);
  }

  if (result.evidencia_faltante) {
    const missing = element("div", null, "missing");
    missing.append(element("strong", "Evidencia faltante"), element("p", result.evidencia_faltante));
    card.append(missing);
  }

  const documents = Array.isArray(result.documentos) ? result.documentos : [];
  if (documents.length) {
    card.append(element("p", "Documentos del índice · " + documents.length, "document-meta"));
    const scroll = element("div", null, "document-scroll");
    for (const doc of documents) {
      const row = element("div", null, "document");
      row.append(sourceLink(doc.url, doc.titulo || "Documento"));
      const pages = Array.isArray(doc.paginas_procesadas) ? doc.paginas_procesadas.length : 0;
      row.append(element("small", pages + (pages === 1 ? " página" : " páginas")));
      scroll.append(row);
    }
    card.append(scroll);
  }

  card.append(element("p", status.footnote, "response-foot"));
  return wrap;
}

function renderUserMessage(message) {
  const wrap = element("div", null, "msg msg-user");
  if (message.ts) wrap.append(element("span", "Vos · " + timeLabel(message.ts), "msg-meta"));
  wrap.append(element("div", message.text || "", "user-bubble"));
  return wrap;
}

function renderAssistantMessage(message) {
  if (message.pending) {
    const { wrap, card } = assistantShell("Consultando", "");
    const loading = element("div", null, "loading");
    loading.append(element("span", null, "loading-dot"), element("span", "Buscando evidencia y preparando la respuesta…"));
    card.append(loading);
    return wrap;
  }
  if (message.error) {
    const { wrap, card } = assistantShell("Error de consulta", "error", message.ts);
    card.append(element("p", message.error, "message"));
    return wrap;
  }
  return renderResult(message.result || {}, message.ts);
}

function renderHistory() {
  historyList.replaceChildren();
  const count = state.chats.length;
  historyCount.textContent = String(count).padStart(2, "0");
  historyEmpty.hidden = count > 0;
  state.chats.forEach((chat, index) => {
    const row = element("div", null, "history-row" + (chat.id === state.activeId ? " active" : ""));
    const open = element("button", null, "history-open");
    open.type = "button";
    open.setAttribute("aria-label", "Abrir consulta: " + chat.title);
    open.append(
      element("span", String(index + 1).padStart(2, "0"), "history-index"),
      element("span", truncate(chat.title, 68), "history-title")
    );
    open.addEventListener("click", () => {
      state.activeId = chat.id;
      closeSidebar();
      renderHistory();
      renderThread();
    });
    const remove = element("button", "×", "history-delete");
    remove.type = "button";
    remove.setAttribute("aria-label", "Eliminar consulta: " + chat.title);
    remove.addEventListener("click", () => deleteChat(chat.id));
    row.append(open, remove);
    historyList.append(row);
  });
}

async function deleteChat(id) {
  pendingDeletions.add(id);
  await commitChats(chats => chats.filter(chat => chat.id !== id));
  scheduleLeaseExpiry();
  renderHistory();
  renderThread();
}

function renderThread() {
  const chat = activeChat();
  if (!chat || chat.messages.length === 0) {
    emptyState.hidden = false;
    thread.hidden = true;
    thread.replaceChildren();
    chatTitle.textContent = "Nueva consulta";
    return;
  }
  emptyState.hidden = true;
  thread.hidden = false;
  thread.replaceChildren();
  for (const message of chat.messages) {
    thread.append(message.role === "user" ? renderUserMessage(message) : renderAssistantMessage(message));
  }
  chatTitle.textContent = chat.title || "Nueva consulta";
}

function scrollToBottom(animate) {
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  threadWrap.scrollTo({ top: threadWrap.scrollHeight, behavior: animate && !reduce ? "smooth" : "auto" });
}

function updateComposer() {
  const length = question.value.length;
  charCount.textContent = length + " / " + MAX_QUESTION.toLocaleString("es-AR");
  submit.disabled = state.pending || !question.value.trim();
  submitLabel.textContent = state.pending ? "Consultando…" : "Consultar";
}

function releaseActiveRequests() {
  if (!activePending.size) return;
  const ids = Array.from(activePending);
  activePending.clear();
  for (const id of ids) {
    try {
      window.localStorage.removeItem(ACTIVE_PREFIX + id);
    } catch {
      /* Sin almacenamiento local: nada que limpiar. */
    }
  }
}

async function submitQuestion(rawText) {
  const text = String(rawText || "").trim();
  if (!text || state.pending) return;
  refreshChatsFromStorage();
  state.pending = true;
  closeSidebar();
  const chat = ensureChat();
  if (chat.messages.length === 0) chat.title = truncate(text, MAX_TITLE);
  const now = Date.now();
  const userMessage = { id: newMessageId(), role: "user", text, ts: now };
  const pendingMessage = { id: newMessageId(), role: "assistant", pending: true, ts: now };
  localMessageEdits.add(userMessage.id);
  localMessageEdits.add(pendingMessage.id);
  markActive(pendingMessage.id);
  await persistQuestion(chat, userMessage, pendingMessage);
  question.value = "";
  updateComposer();
  thread.setAttribute("aria-busy", "true");
  renderHistory();
  renderThread();
  scrollToBottom(false);

  let finalMessage = { id: pendingMessage.id, role: "assistant", error: "No fue posible completar la consulta. Volvé a intentarlo en unos momentos.", ts: Date.now() };
  try {
    const reply = await fetch("/consultas", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta: text }),
    });
    if (!reply.ok) {
      let detail = "";
      try {
        const payload = await reply.json();
        if (payload && typeof payload.detail === "string") detail = payload.detail;
      } catch {
        detail = "";
      }
      throw new Error(detail || "No fue posible completar la consulta (HTTP " + reply.status + ").");
    }
    const result = await reply.json();
    finalMessage = { id: pendingMessage.id, role: "assistant", result, ts: Date.now() };
  } catch (error) {
    const base = error instanceof Error && error.message ? error.message : "No fue posible completar la consulta.";
    const message = base.replace(/\s+$/, "") + (base.trim().endsWith(".") ? "" : ".") + " Volvé a intentarlo en unos momentos.";
    finalMessage = { id: pendingMessage.id, role: "assistant", error: message, ts: Date.now() };
  } finally {
    localMessageEdits.add(finalMessage.id);
    thread.setAttribute("aria-busy", "false");
    await persistResolvedMessage(chat.id, pendingMessage.id, finalMessage);
    unmarkActive(pendingMessage.id);
    state.pending = false;
    renderHistory();
    renderThread();
    updateComposer();
    scrollToBottom(true);
    scheduleLeaseExpiry();
    question.focus();
  }
}

function openSidebar() {
  appShell.classList.add("sidebar-open");
  menuToggle.setAttribute("aria-expanded", "true");
  scrim.hidden = false;
}

function closeSidebar() {
  const focusInside = sidebar.contains(document.activeElement);
  appShell.classList.remove("sidebar-open");
  menuToggle.setAttribute("aria-expanded", "false");
  scrim.hidden = true;
  if (focusInside) question.focus();
}

function toggleSidebar() {
  if (appShell.classList.contains("sidebar-open")) closeSidebar();
  else openSidebar();
}

for (const card of document.querySelectorAll("[data-question]")) {
  card.addEventListener("click", () => {
    const query = card.dataset.question;
    if (query) submitQuestion(query);
  });
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const text = question.value;
  if (!text.trim() || state.pending) return;
  submitQuestion(text);
});

question.addEventListener("input", updateComposer);
question.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (question.value.trim() && !state.pending) form.requestSubmit();
  }
});

newChatButton.addEventListener("click", () => {
  state.activeId = null;
  question.value = "";
  updateComposer();
  closeSidebar();
  renderHistory();
  renderThread();
  question.focus();
});

menuToggle.addEventListener("click", toggleSidebar);
scrim.addEventListener("click", closeSidebar);
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && appShell.classList.contains("sidebar-open")) closeSidebar();
});
window.addEventListener("storage", event => {
  const isActiveLease = typeof event.key === "string" && event.key.startsWith(ACTIVE_PREFIX);
  if (event.key !== null && event.key !== STORAGE_KEY && !isActiveLease) return;
  if (event.key === null) {
    state.chats = [];
    state.activeId = null;
    dirtyMemory = false;
    seenStoredIds.clear();
    localMessageEdits.clear();
    pendingDeletions.clear();
    renderHistory();
    renderThread();
    if (!state.pending) scheduleLeaseExpiry();
    return;
  }
  if (state.pending) return;
  refreshChatsFromStorage();
  renderHistory();
  renderThread();
  scheduleLeaseExpiry();
});
window.addEventListener("pagehide", releaseActiveRequests);

refreshChatsFromStorage();
state.activeId = null;
renderHistory();
renderThread();
scheduleLeaseExpiry();
updateComposer();
