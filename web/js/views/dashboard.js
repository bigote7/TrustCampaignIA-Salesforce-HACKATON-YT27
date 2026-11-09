import { api } from "../api.js";
import { currentRole } from "../auth.js";
import { barChart, lineChart, ringChart } from "../charts.js";
import { emptyState, mountTemplate, skeleton, statusBadge } from "../ui.js";

const STATUS_LABEL = { approved: "Approuvées", needs_review: "À relire", blocked: "Bloquées" };
const STATUS_COLOR = { approved: "var(--ok)", needs_review: "var(--warn)", blocked: "var(--bad)" };
const KIND_LABEL = { campaign: "Campagne", import: "Import", action: "Action" };

export function render(root) {
  mountTemplate("view-dashboard", root);
  bindShortcuts();
  loadDashboard();
  document.getElementById("btn-dash-retry").addEventListener("click", loadDashboard);
}

function bindShortcuts() {
  const host = document.getElementById("dash-shortcuts");
  host.replaceChildren();
  const importer = shortcut("#/imports", "Importer");
  host.append(importer);
  if (currentRole() === "admin") {
    host.append(shortcut("#/campaigns/new", "Nouvelle campagne"));
  }
}

function shortcut(href, label) {
  const link = document.createElement("a");
  link.className = "btn btn-secondary btn-sm";
  link.href = href;
  link.textContent = label;
  return link;
}

async function loadDashboard() {
  const body = document.getElementById("dash-body");
  const errorBox = document.getElementById("dash-error");
  errorBox.hidden = true;
  body.replaceChildren(skeleton(8));
  try {
    const data = await api("/dashboard");
    paint(body, data);
  } catch (error) {
    body.replaceChildren();
    errorBox.hidden = false;
    document.getElementById("dash-error-text").textContent = error.message || String(error);
  }
}

function paint(body, data) {
  body.replaceChildren();
  const kpis = document.createElement("div");
  kpis.className = "kpi-grid";
  const observed = data.response && data.response.observed;
  const predicted = data.response && data.response.predicted;
  const alerts = (data.security_alerts_30d || []).reduce((sum, item) => sum + (item.count || 0), 0);
  kpis.append(
    kpi("Contacts", formatInt(data.contacts_count)),
    kpi("Retenus par le ciblage", formatInt(data.targeting && data.targeting.selected_count)),
    kpi("Taux observé", formatPct(observed)),
    kpi("Taux prédit", formatPct(predicted)),
    kpi("Alertes 30 jours", formatInt(alerts)),
  );
  body.append(kpis);

  const charts = document.createElement("div");
  charts.className = "chart-grid";
  charts.append(
    chartCard(
      "Campagnes par statut",
      barChart(statusBars(data.campaigns_by_status), "Campagnes par statut"),
      !hasValues(data.campaigns_by_status),
      "Aucune campagne pour ce tenant.",
    ),
    chartCard(
      "Alertes par type",
      ringChart(alertSlices(data.security_alerts_30d), "Alertes de sécurité par type"),
      !(data.security_alerts_30d || []).length,
      "Aucune alerte sur 30 jours.",
      alertLegend(data.security_alerts_30d),
    ),
    chartCard(
      "Alertes sur 30 jours",
      lineChart(dayPoints(data.alerts_by_day), "Volume d’alertes sur 30 jours"),
      !(data.alerts_by_day || []).some((item) => item.count > 0),
      "Pas encore de série temporelle.",
    ),
  );
  body.append(charts);

  const lower = document.createElement("div");
  lower.className = "dash-columns";
  lower.append(importsCard(data.imports_recent || []), activityCard(data.activity || []));
  body.append(lower);
}

function kpi(label, value) {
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

function chartCard(title, svg, empty, emptyText, legend) {
  const card = document.createElement("section");
  card.className = "card chart-card";
  const heading = document.createElement("h2");
  heading.textContent = title;
  card.append(heading);
  if (empty) {
    card.append(emptyState("Aucune donnée.", emptyText));
    return card;
  }
  card.append(svg);
  if (legend) card.append(legend);
  return card;
}

function statusBars(byStatus) {
  return ["approved", "needs_review", "blocked"].map((status) => ({
    label: STATUS_LABEL[status],
    value: (byStatus && byStatus[status]) || 0,
    color: STATUS_COLOR[status],
  }));
}

function alertSlices(alerts) {
  const palette = ["var(--bad)", "var(--warn)", "var(--accent)", "var(--ok)", "var(--ink)"];
  return (alerts || []).map((item, index) => ({
    label: item.type,
    value: item.count,
    color: palette[index % palette.length],
  }));
}

function alertLegend(alerts) {
  const list = document.createElement("ul");
  list.className = "chart-legend";
  (alerts || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item.type + " · " + item.count;
    list.append(li);
  });
  return list;
}

function dayPoints(series) {
  return (series || []).map((item) => ({
    label: (item.day || "").slice(5),
    value: item.count || 0,
  }));
}

function importsCard(rows) {
  const card = document.createElement("section");
  card.className = "card";
  const heading = document.createElement("h2");
  heading.textContent = "Imports récents";
  card.append(heading);
  if (!rows.length) {
    card.append(emptyState("Aucun import.", "Le raccourci Importer envoie un CSV vers POST /imports."));
    return card;
  }
  const list = document.createElement("ul");
  list.className = "activity";
  rows.forEach((item) => {
    list.append(activityItem("import", item.filename, item.status, item.created_at));
  });
  card.append(list);
  return card;
}

function activityCard(rows) {
  const card = document.createElement("section");
  card.className = "card";
  const heading = document.createElement("h2");
  heading.textContent = "Activité récente";
  card.append(heading);
  if (!rows.length) {
    card.append(emptyState("Aucune activité récente.", "Les campagnes, imports et actions agent apparaîtront ici."));
    return card;
  }
  const list = document.createElement("ul");
  list.className = "activity";
  rows.forEach((item) => {
    list.append(activityItem(item.kind, item.title, item.status, item.at));
  });
  card.append(list);
  return card;
}

function activityItem(kind, title, status, at) {
  const li = document.createElement("li");
  const when = document.createElement("time");
  when.textContent = at || "";
  const label = document.createElement("span");
  label.className = "activity-kind";
  label.textContent = KIND_LABEL[kind] || kind || "";
  const name = document.createElement("strong");
  name.textContent = title || "—";
  li.append(when, label, name);
  if (status) li.append(statusBadge(status));
  return li;
}

function hasValues(byStatus) {
  return Object.values(byStatus || {}).some((value) => value > 0);
}

function formatInt(value) {
  if (value == null) return "—";
  return String(value);
}

function formatPct(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return (Number(value) * 100).toFixed(1) + " %";
}
