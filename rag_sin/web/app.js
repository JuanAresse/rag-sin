"use strict";
const form = document.querySelector("#query");
const question = document.querySelector("#question");
const submit = document.querySelector("#submit");
const response = document.querySelector("#response");

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function heading(label, state) {
  response.replaceChildren(element("h2", "Resultado"), element("span", label, "badge " + state));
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

function citationView(citation) {
  const card = element("div", null, "citation");
  card.append(sourceLink(citation.url, citation.norma + " · PDF, página " + citation.pagina_pdf));
  card.append(element("small", citation.articulo ? "Artículo " + citation.articulo : "Fuente documental"));
  const details = element("details");
  details.append(element("summary", "Ver pasaje citado"), element("blockquote", citation.fragmento));
  card.append(details);
  return card;
}

function render(result) {
  const labels = {completa: "Respuesta completa", parcial: "Respuesta parcial", abstencion: "Evidencia insuficiente"};
  heading(result.tipo === "fuera_de_alcance" ? "Fuera de alcance" : labels[result.estado], result.estado);
  if (result.mensaje) {
    const message = result.tipo === "inventario" ? result.mensaje.split("\n\n")[0] : result.mensaje;
    response.append(element("p", message, "message"));
  }
  for (const claim of result.afirmaciones) {
    const block = element("article", null, "claim");
    block.append(element("p", claim.texto));
    const citations = element("div", null, "sources");
    for (const citation of claim.citas) citations.append(citationView(citation));
    block.append(citations);
    response.append(block);
  }
  if (result.evidencia_faltante) {
    const missing = element("div", null, "missing");
    missing.append(element("strong", "Evidencia faltante"), element("p", result.evidencia_faltante));
    response.append(missing);
  }
  for (const doc of result.documentos) {
    const card = element("div", null, "document");
    card.append(sourceLink(doc.url, doc.titulo), element("small", " · " + doc.paginas_procesadas.length + " páginas procesadas"));
    response.append(card);
  }
}

for (const example of document.querySelectorAll("[data-question]")) {
  example.addEventListener("click", () => {
    question.value = example.dataset.question;
    question.focus();
  });
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled || !question.value.trim()) return;
  response.hidden = false;
  response.setAttribute("aria-busy", "true");
  submit.disabled = true;
  submit.textContent = "Consultando…";
  response.replaceChildren(element("p", "Buscando evidencia y preparando la respuesta…"));
  try {
    const reply = await fetch("/consultas", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({pregunta: question.value.trim()})
    });
    if (!reply.ok) throw new Error("No fue posible completar la consulta (HTTP " + reply.status + ").");
    render(await reply.json());
  } catch (error) {
    heading("Error de consulta", "error");
    response.append(element("p", error.message + " Volvé a intentarlo en unos momentos."));
  } finally {
    response.setAttribute("aria-busy", "false");
    submit.disabled = false;
    submit.textContent = "Consultar →";
  }
});
