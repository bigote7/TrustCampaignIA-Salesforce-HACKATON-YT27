import { api } from "../api.js";
import { currentRole, setCrmChip } from "../auth.js";
import { barChart } from "../charts.js";
import { go } from "../router.js";
import { emptyActions, emptyState, errorState, mountTemplate, statusBadge, toast } from "../ui.js";

const STATUS_LABEL = { approved: "Approuvées", needs_review: "À relire", blocked: "Bloquées" };
const STATUS_COLOR = { approved: "var(--ok)", needs_review: "var(--warn)", blocked: "var(--bad)" };
const KIND_LABEL = { campaign: "Campagne", import: "Import", action: "Action", alert: "Alerte" };

export function render(root) {
  mountTemplate("view-dashboard", root);
  document.getElementById("dash-shortcuts").replaceChildren();
  const retry = document.getElementById("btn-dash-retry");
  if (retry) {
    retry.textContent = "Réessayer";
    retry.onclick = () => loadDashboard();
  }
  loadDashboard();
}

function primaryLink(href, label) {
  const link = document.createElement("a");
  link.className = "btn";
  link.href = href;
  link.textContent = label;
  link.addEventListener("click", (event) => {
    event.preventDefault();
    go(href, true);
  });
  return link;
}

let dashReq = 0;

async function loadDashboard() {
  const body = document.getElementById("dash-body");
  const errorBox = document.getElementById("dash-error");
  if (!body || !errorBox) return;
  const req = ++dashReq;
  errorBox.hidden = true;
  body.replaceChildren(dashSkeleton());
  try {
    const data = await api("/dashboard");
    if (req !== dashReq || !document.getElementById("dash-body")) return;
    paint(body, data);
  } catch (error) {
    if (req !== dashReq || !document.getElementById("dash-body")) return;
    const demoBanner = document.getElementById("dash-demo-banner");
    if (demoBanner) demoBanner.hidden = true;
    document.getElementById("dash-shortcuts").replaceChildren();
    body.replaceChildren();
    const message = error.message || String(error);
    errorBox.hidden = false;
    document.getElementById("dash-error-text").textContent = message;
    const retry = document.getElementById("btn-dash-retry");
    if (retry && /session expir/i.test(message)) {
      retry.textContent = "Se reconnecter";
      retry.onclick = () => go("#/login", true);
    } else if (retry) {
      retry.textContent = "Réessayer";
      retry.onclick = loadDashboard;
    }
  }
}

function paint(body, data) {
  const demoBanner = document.getElementById("dash-demo-banner");
  if (demoBanner) demoBanner.hidden = !data.is_demo_workspace;
  setCrmChip(data.crm_source);
  paintPrimaryCta(data);
  body.replaceChildren();
  appendSafe(body, () => heroBlock(data));
  if ((Number(data.contacts_count) || 0) <= 0) {
    appendSafe(body, () => emptyDataBlock());
    return;
  }
  appendSafe(body, () => todoBlock(data));
  appendSafe(body, () => engageBlock(data));
  appendSafe(body, () => chartBlock(data));
  appendSafe(body, () => activityCard(data.activity || []));
}

function emptyDataBlock() {
  const empty = emptyState("Aucune donnée");
  if (currentRole() === "admin") {
    const load = document.createElement("button");
    load.type = "button";
    load.className = "btn";
    load.id = "btn-demo-load-empty";
    load.textContent = "Charger l'exemple";
    load.addEventListener("click", loadDemo);
    empty.append(emptyActions(load));
  }
  return empty;
}

function paintPrimaryCta(data) {
  const host = document.getElementById("dash-shortcuts");
  host.replaceChildren();
  if (currentRole() !== "admin") return;
  const jury = document.createElement("button");
  jury.type = "button";
  jury.className = "btn";
  jury.id = "btn-jury-demo";
  jury.textContent = "Lancer la démo";
  jury.addEventListener("click", async () => {
    const { startJuryDemo } = await import("../demo.js");
    startJuryDemo();
  });
  host.append(jury);
  const campaign = primaryLink("#/campagne/contacts", "Ouvrir la campagne →");
  campaign.className = "btn";
  host.append(campaign);
  const contacts = Number(data.contacts_count) || 0;
  if (contacts <= 0) {
    const load = document.createElement("button");
    load.type = "button";
    load.className = "btn btn-secondary";
    load.id = "btn-demo-load";
    load.textContent = "Charger l'exemple";
    load.addEventListener("click", loadDemo);
    host.append(load);
  }
}

function appendSafe(body, builder) {
  try {
    body.append(builder());
  } catch (error) {
    body.append(errorState("Zone indisponible.", error.message || String(error), loadDashboard));
  }
}

function todoBlock(data) {
  const card = document.createElement("section");
  card.className = "card dash-todo";
  const heading = document.createElement("h2");
  heading.textContent = "À faire";
  card.append(heading);
  const todo = data.todo || {};
  const items = Array.isArray(todo.items) ? todo.items : [];
  if (!items.length) {
    const idle = document.createElement("p");
    idle.className = "hint";
    idle.textContent = oneLine(todo.idle || "Rien à traiter.");
    card.append(idle);
    return card;
  }
  const list = document.createElement("ul");
  list.className = "todo-list";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.className = "todo-row";
    const text = document.createElement("p");
    text.className = "todo-text";
    text.textContent = oneLine(item.text || "");
    const action = document.createElement("a");
    action.className = "btn btn-secondary btn-sm";
    action.href = item.href || "#/dashboard";
    action.textContent = item.action || "Ouvrir";
    action.addEventListener("click", (event) => {
      event.preventDefault();
      go(item.href || "#/dashboard", true);
    });
    li.append(text, action);
    list.append(li);
  });
  card.append(list);
  return card;
}

function heroBlock(data) {
  const wrap = document.createElement("div");
  wrap.className = "dash-hero";
  wrap.append(
    contactCard(data),
    targetingCard(data),
    alertsCard(data),
  );
  return wrap;
}

function contactCard(data) {
  const card = kpiCard("Contacts", formatInt(data.contacts_count));
  if (String(data.crm_source || "").toLowerCase() === "salesforce") {
    const head = document.createElement("div");
    head.className = "kpi-head";
    const caption = card.querySelector(".hint");
    if (caption) {
      caption.remove();
      head.append(caption);
    }
    const badge = document.createElement("span");
    badge.className = "badge badge-sf";
    badge.textContent = "Salesforce";
    head.append(badge);
    card.prepend(head);
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = "contacts synchronisés · e-mails masqués";
    card.append(note);
  }
  return card;
}

function targetingCard(data) {
  const targeting = data.targeting || {};
  const selected = Number(targeting.selected_count) || 0;
  const card = kpiCard("Retenus", formatInt(selected));
  if (selected > 0) {
    const badge = document.createElement("span");
    badge.className = "badge " + (targeting.badge || "estimation");
    badge.textContent = targetingBadge(targeting);
    card.append(badge);
  }
  return card;
}

function targetingBadge(targeting) {
  const code = targeting && targeting.badge;
  if (code === "tenant") return "Modèle de votre organisation";
  if (code === "estimation") return "Estimation";
  return (targeting && targeting.badge_label) || "Estimation";
}

function alertsCard(data) {
  const kinds = data.alerts_by_kind || emptyKinds(data.security_alerts_30d);
  const total = Number(kinds.total) || 0;
  const card = kpiCard("Alertes", formatInt(total));
  if (total > 0) card.classList.add("kpi-hot");
  return card;
}

function emptyKinds(rows) {
  const kinds = { injection: 0, pii: 0, promises: 0, other: 0, total: 0 };
  (rows || []).forEach((item) => {
    const code = String((item && item.type) || "");
    const prefix = code.split(".")[0];
    const key = prefix === "injection" ? "injection" : prefix === "pii" ? "pii" : prefix === "policy" ? "promises" : "other";
    const count = Number(item && item.count) || 0;
    kinds[key] += count;
    kinds.total += count;
  });
  return kinds;
}

function kpiCard(label, value) {
  const card = document.createElement("section");
  card.className = "card kpi";
  const caption = document.createElement("p");
  caption.className = "hint";
  caption.textContent = label;
  const strong = document.createElement("p");
  strong.className = "kpi-value";
  strong.textContent = value;
  card.append(caption, strong);
  return card;
}

function engageBlock(data) {
  const card = document.createElement("section");
  card.className = "card dash-engage";
  const head = document.createElement("div");
  head.className = "dash-card-head";
  const heading = document.createElement("h2");
  heading.textContent = "Engagement";
  head.append(heading);
  if (data.engagement_is_sample) head.append(sampleBadge());
  card.append(head);
  if (data.engagement_is_sample) {
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = "Chiffres de démo — aucun envoi.";
    card.append(hint);
  }
  const delivered = formatZeroDash(data.delivered);
  const opens = formatZeroDash(data.opens);
  const clicks = formatZeroDash(data.clicks);
  const observed = data.response && data.response.observed;
  const predicted = data.response && data.response.predicted;
  if (!hasEngagement(data)) {
    const empty = document.createElement("p");
    empty.className = "hint";
    empty.textContent = "Pas encore d’engagement";
    card.append(empty);
  } else {
    const list = document.createElement("dl");
    list.className = "dash-engage-rows";
    appendMetric(list, "Préparés (non envoyés)", formatInt(data.prepared_sends));
    appendMetric(list, "Délivrés", delivered);
    appendMetric(list, "Ouvertures", opens);
    appendMetric(list, "Clics", clicks);
    appendMetric(list, "Taux observé", formatPct(observed), data.observed_is_sample);
    card.append(list);
  }
  if (predicted != null && !Number.isNaN(Number(predicted))) {
    const rate = document.createElement("p");
    rate.className = "dash-predicted";
    rate.textContent = "Taux attendu : " + formatPct(predicted);
    card.append(rate);
  }
  return card;
}

function sampleBadge() {
  const badge = document.createElement("span");
  badge.className = "badge estimation";
  badge.textContent = "Données d'exemple";
  return badge;
}

function appendMetric(list, label, value, sample) {
  const dt = document.createElement("dt");
  if (sample) {
    dt.className = "dash-metric-label";
    const name = document.createElement("span");
    name.textContent = label;
    dt.append(name, sampleBadge());
  } else {
    dt.textContent = label;
  }
  const dd = document.createElement("dd");
  dd.textContent = value;
  list.append(dt, dd);
}

function hasEngagement(data) {
  return Number(data.delivered) > 0 || Number(data.opens) > 0 || Number(data.clicks) > 0;
}

function chartBlock(data) {
  const card = document.createElement("section");
  card.className = "card chart-card";
  const heading = document.createElement("h2");
  heading.textContent = "Campagnes par statut";
  card.append(heading);
  const bars = statusBars(data.campaigns_by_status);
  if (!hasValues(data.campaigns_by_status)) {
    const empty = emptyState("Aucune campagne");
    empty.append(emptyActions(primaryLink("#/campagne/contacts", "Lancer une campagne")));
    card.append(empty);
    return card;
  }
  card.append(barChart(bars, "Campagnes par statut"));
  card.append(statusTable(bars));
  return card;
}

function statusTable(bars) {
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");
  table.className = "data-table dash-alt-table";
  const caption = document.createElement("caption");
  caption.textContent = "Campagnes par statut";
  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  ["Statut", "Nombre"].forEach((label) => {
    const th = document.createElement("th");
    th.textContent = label;
    th.scope = "col";
    headRow.append(th);
  });
  thead.append(headRow);
  const tbody = document.createElement("tbody");
  bars.forEach((item) => {
    const row = document.createElement("tr");
    const status = document.createElement("th");
    status.scope = "row";
    status.textContent = item.label;
    const count = document.createElement("td");
    count.textContent = String(item.value);
    row.append(status, count);
    tbody.append(row);
  });
  table.append(caption, thead, tbody);
  wrap.append(table);
  return wrap;
}

function statusBars(byStatus) {
  return ["approved", "needs_review", "blocked"].map((status) => ({
    label: STATUS_LABEL[status],
    value: (byStatus && byStatus[status]) || 0,
    color: STATUS_COLOR[status],
  }));
}

function activityCard(rows) {
  const card = document.createElement("section");
  card.className = "card";
  const heading = document.createElement("h2");
  heading.textContent = "Activité récente";
  card.append(heading);
  if (!rows.length) {
    const empty = emptyState("Aucune activité");
    empty.append(emptyActions(primaryLink("#/campagne/contacts", "Lancer une campagne")));
    card.append(empty);
    return card;
  }
  const list = document.createElement("ul");
  list.className = "activity";
  rows.slice(0, 5).forEach((item) => {
    list.append(activityItem(item));
  });
  card.append(list);
  return card;
}

function activityItem(item) {
  const kind = item && item.kind;
  const title = item && item.title;
  const status = item && item.status;
  const at = item && item.at;
  const li = document.createElement("li");
  li.className = "activity-row";
  li.style.cursor = "pointer";
  li.title = "Voir dans l'historique";
  li.addEventListener("click", () => go("#/history", true));
  const when = document.createElement("time");
  if (at) when.dateTime = at;
  when.textContent = relativeTime(at);
  const label = document.createElement("span");
  label.className = "activity-kind";
  label.textContent = KIND_LABEL[kind] || "Action";
  const name = document.createElement("strong");
  name.textContent = title || "Sans titre";
  li.append(when, label, name);
  if (status) li.append(statusBadge(status));
  return li;
}

function relativeTime(iso) {
  if (!iso) return "";
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return String(iso);
  const seconds = Math.max(0, (Date.now() - then) / 1000);
  if (seconds < 60) return "à l’instant";
  if (seconds < 3600) return "il y a " + Math.floor(seconds / 60) + " min";
  if (seconds < 86400) return "il y a " + Math.floor(seconds / 3600) + " h";
  if (seconds < 86400 * 7) return "il y a " + Math.floor(seconds / 86400) + " j";
  return String(iso).slice(0, 10);
}

async function loadDemo() {
  const buttons = [
    document.getElementById("btn-demo-load"),
    document.getElementById("btn-demo-load-empty"),
  ].filter(Boolean);
  buttons.forEach((button) => {
    button.disabled = true;
  });
  try {
    await api("/demo/load", { method: "POST" });
    toast("Données d’exemple chargées.");
    await loadDashboard();
  } catch (error) {
    buttons.forEach((button) => {
      button.disabled = false;
    });
    toast(error.message || String(error), "error");
  }
}

function dashSkeleton() {
  const wrap = document.createElement("div");
  wrap.className = "dash-skel";
  wrap.setAttribute("aria-busy", "true");
  wrap.setAttribute("aria-label", "Chargement");
  ["dash-skel-todo", "dash-skel-hero", "dash-skel-engage", "dash-skel-chart", "dash-skel-activity"].forEach((name) => {
    const block = document.createElement("div");
    block.className = "skeleton-block " + name;
    wrap.append(block);
  });
  return wrap;
}

function hasValues(byStatus) {
  return Object.values(byStatus || {}).some((value) => value > 0);
}

function oneLine(text) {
  return String(text || "").replace(/\s+/g, " ").trim();
}

function formatInt(value) {
  if (value == null) return "0";
  return String(value);
}

function formatPct(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return (Number(value) * 100).toFixed(1) + " %";
}

function formatZeroDash(value) {
  if (value == null || Number.isNaN(Number(value)) || Number(value) === 0) return "—";
  return String(value);
}
