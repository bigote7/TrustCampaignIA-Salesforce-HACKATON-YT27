import { api, invoke } from "../api.js";
import { currentRole } from "../auth.js";
import {
  emptyActions,
  emptyState,
  errorState,
  mountTemplate,
  normalizeStatus,
  oneLineError,
  skeleton,
  toast,
} from "../ui.js";

const PAGE = 20;
const HIGHLIGHT_KEY = "tc_history_highlight";
const FILTERS = [
  { id: "all", label: "Tout" },
  { id: "drafts", label: "Mes brouillons" },
  { id: "demo", label: "Démo" },
  { id: "blocked", label: "Bloqués" },
];

let historyDemoBound = false;
let allRows = [];
let shown = 0;
let activeFilter = "all";

export function render(root) {
  mountTemplate("view-history", root);
  document.getElementById("btn-hist").addEventListener("click", () => loadHistory());
  const more = document.getElementById("btn-hist-more");
  if (more) more.addEventListener("click", showMore);
  paintToolbar();
  bindHistoryDemo();
  loadHistory().then(() => maybeShowDemoFinale());
}

function paintToolbar() {
  const filtersHost = document.getElementById("hist-filters");
  const legendHost = document.getElementById("hist-legend");
  if (filtersHost) {
    filtersHost.replaceChildren();
    FILTERS.forEach((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-secondary btn-sm hist-filter";
      button.dataset.filter = item.id;
      button.textContent = item.label;
      button.setAttribute("aria-pressed", item.id === activeFilter ? "true" : "false");
      button.addEventListener("click", () => setFilter(item.id));
      filtersHost.append(button);
    });
  }
  if (legendHost) {
    legendHost.replaceChildren();
    const real = document.createElement("span");
    real.className = "hist-legend-item";
    const realMark = document.createElement("span");
    realMark.className = "hist-legend-dot hist-legend-dot-real";
    realMark.setAttribute("aria-hidden", "true");
    realMark.textContent = "●";
    real.append(realMark, document.createTextNode(" Réel"));
    const sep = document.createElement("span");
    sep.className = "hist-legend-sep";
    sep.setAttribute("aria-hidden", "true");
    sep.textContent = " · ";
    const demo = document.createElement("span");
    demo.className = "hist-legend-item";
    const demoMark = document.createElement("span");
    demoMark.className = "hist-legend-dot hist-legend-dot-demo";
    demoMark.setAttribute("aria-hidden", "true");
    demoMark.textContent = "○";
    demo.append(demoMark, document.createTextNode(" Simulé"));
    legendHost.append(real, sep, demo);
  }
}

function setFilter(id) {
  activeFilter = id;
  document.querySelectorAll(".hist-filter").forEach((button) => {
    button.setAttribute("aria-pressed", button.dataset.filter === id ? "true" : "false");
  });
  shown = 0;
  paintList();
}

function bindHistoryDemo() {
  if (historyDemoBound) return;
  historyDemoBound = true;
  window.addEventListener("tc-demo", (event) => {
    const phase = event && event.detail && event.detail.phase;
    if (phase === "history" || phase === "finale") maybeShowDemoFinale(event.detail && event.detail.message);
  });
}

async function maybeShowDemoFinale(message) {
  const { getDemoPhase } = await import("../demo.js");
  const phase = getDemoPhase();
  if (phase !== "history" && phase !== "finale") return;
  let box = document.getElementById("demo-finale");
  if (!box) {
    box = document.createElement("div");
    box.id = "demo-finale";
    box.className = "demo-finale card";
    box.setAttribute("role", "status");
    const host = document.getElementById("out-hist");
    if (host && host.parentNode) host.parentNode.insertBefore(box, host);
    else {
      const view = document.getElementById("view");
      if (view) view.append(box);
    }
  }
  box.textContent = message || "Rien n'est envoyé sans validation humaine.";
}

async function loadHistory() {
  const host = document.getElementById("out-hist");
  if (!host) return;
  host.className = "hist-list";
  host.replaceChildren(skeleton(5));
  closeDetail();

  const draftsResult = await settle(() => api("/campaigns/drafts?status=ready&limit=50&offset=0"));
  const perfResult = await settle(() => invoke("campaign_performance", {}));

  if (!draftsResult.ok && !perfResult.ok) {
    const message = draftsResult.error || perfResult.error || "Erreur";
    host.replaceChildren(errorState("Historique indisponible.", message, () => loadHistory()));
    return;
  }

  const drafts = draftsResult.ok ? (draftsResult.value.drafts || []).map(mapDraft) : [];
  const campaigns = perfResult.ok ? (perfResult.value.campaigns || []).map(mapCampaign) : [];
  allRows = drafts.concat(campaigns).sort((a, b) => String(b.sortAt).localeCompare(String(a.sortAt)));
  shown = 0;
  paintList();

  if (!draftsResult.ok) {
    toast("Brouillons approuvés indisponibles : " + (draftsResult.error || "erreur"), "error");
  } else if (!perfResult.ok) {
    toast("Campagnes démo indisponibles : " + (perfResult.error || "erreur"), "error");
  }
}

async function settle(fn) {
  try {
    return { ok: true, value: await fn() };
  } catch (error) {
    return { ok: false, error: error && error.message ? error.message : String(error) };
  }
}

function mapDraft(row) {
  return {
    kind: "draft",
    type: "draft",
    id: row.id,
    name: row.subject || ("Brouillon · " + (row.segment || "sans segment")),
    typeLabel: "Brouillon approuvé",
    status: "approved",
    statusKey: "approved",
    author: row.author_email || "—",
    sortAt: row.updated_at || row.created_at || "",
    updatedAt: row.updated_at || row.created_at || "",
  };
}

function mapCampaign(row) {
  const normalized = normalizeStatus(row.status || "approved");
  return {
    kind: "campaign",
    type: "demo",
    id: row.campaign_id || row.id,
    name: row.campaign_name || "Campagne",
    typeLabel: "Campagne démo",
    status: normalized,
    statusKey: statusKey(normalized),
    author: "—",
    sortAt: row.created_at || "",
    updatedAt: row.created_at || "",
  };
}

function statusKey(normalized) {
  if (normalized === "blocked") return "blocked";
  if (normalized === "needs_review") return "review";
  return "approved";
}

function statusLabel(normalized) {
  if (normalized === "blocked") return "Bloqué";
  if (normalized === "needs_review") return "À relire";
  return "Approuvé";
}

function statusIcon(normalized) {
  if (normalized === "blocked") return "✕";
  if (normalized === "needs_review") return "⚠";
  return "✓";
}

function filteredRows() {
  if (activeFilter === "drafts") return allRows.filter((row) => row.type === "draft");
  if (activeFilter === "demo") return allRows.filter((row) => row.type === "demo");
  if (activeFilter === "blocked") return allRows.filter((row) => row.statusKey === "blocked");
  return allRows.slice();
}

function paintList() {
  const host = document.getElementById("out-hist");
  const moreWrap = document.getElementById("hist-more-wrap");
  if (!host) return;
  const rows = filteredRows();
  if (!allRows.length) {
    const empty = emptyState(
      "Aucune activité",
      "Les brouillons approuvés apparaissent ici après Valider → Approuver.",
    );
    const link = document.createElement("a");
    link.className = "btn";
    link.href = "#/campagne/contacts";
    link.textContent = "Lancer une campagne";
    empty.append(emptyActions(link));
    host.replaceChildren(empty);
    if (moreWrap) moreWrap.hidden = true;
    return;
  }
  if (!rows.length) {
    host.replaceChildren(emptyState("Aucun résultat", "Changez de filtre pour voir d’autres lignes."));
    if (moreWrap) moreWrap.hidden = true;
    return;
  }
  shown = Math.min(Math.max(shown, PAGE), rows.length);
  host.replaceChildren(buildTable(rows.slice(0, shown)));
  if (moreWrap) moreWrap.hidden = shown >= rows.length;
  highlightIfNeeded();
}

function showMore() {
  const host = document.getElementById("out-hist");
  const moreWrap = document.getElementById("hist-more-wrap");
  if (!host) return;
  const rows = filteredRows();
  shown = Math.min(shown + PAGE, rows.length);
  host.replaceChildren(buildTable(rows.slice(0, shown)));
  if (moreWrap) moreWrap.hidden = shown >= rows.length;
}

function buildTable(rows) {
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");
  table.className = "data-table hist-table";
  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  ["Nom", "Type", "Statut", "Mis à jour", "Auteur", ""].forEach((label) => {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = label;
    headRow.append(th);
  });
  thead.append(headRow);
  const tbody = document.createElement("tbody");
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.dataset.rowId = String(row.id || "");
    tr.dataset.type = row.type;
    tr.dataset.status = row.statusKey;
    tr.className = "hist-row" + (row.type === "draft" ? " hist-row-draft" : " hist-row-demo");

    const nameTd = document.createElement("td");
    nameTd.textContent = row.name || "—";

    const typeTd = document.createElement("td");
    typeTd.append(typeBadge(row));

    const statusTd = document.createElement("td");
    statusTd.append(statusChip(row));

    const dateTd = document.createElement("td");
    dateTd.textContent = formatLocalDate(row.updatedAt);

    const authorTd = document.createElement("td");
    authorTd.textContent = row.author || "—";

    const actionTd = document.createElement("td");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-secondary btn-sm";
    btn.textContent = "Voir détail";
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      openDetail(row);
    });
    actionTd.append(btn);
    tr.style.cursor = "pointer";
    tr.title = "Ouvrir le détail";
    tr.addEventListener("click", () => openDetail(row));

    tr.append(nameTd, typeTd, statusTd, dateTd, authorTd, actionTd);
    tbody.append(tr);
  });
  table.append(thead, tbody);
  wrap.append(table);
  return wrap;
}

function typeBadge(row) {
  const span = document.createElement("span");
  span.className = "badge hist-type-badge hist-type-" + row.type;
  const mark = document.createElement("span");
  mark.className = "hist-type-mark";
  mark.setAttribute("aria-hidden", "true");
  mark.textContent = row.type === "draft" ? "●" : "○";
  const label = document.createElement("span");
  label.textContent = row.typeLabel;
  span.append(mark, label);
  return span;
}

function statusChip(row) {
  const wrap = document.createElement("span");
  wrap.className = "badge hist-status-badge " + (row.status || "approved");
  const icon = document.createElement("span");
  icon.className = "hist-status-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = statusIcon(row.status);
  const main = document.createElement("span");
  main.className = "hist-status-main";
  main.textContent = statusLabel(row.status);
  const sub = document.createElement("span");
  sub.className = "hist-status-sub";
  sub.textContent = "non envoyé";
  wrap.append(icon, main, sub);
  return wrap;
}

function highlightIfNeeded() {
  let id = "";
  try {
    id = sessionStorage.getItem(HIGHLIGHT_KEY) || "";
  } catch (_error) {
    id = "";
  }
  if (!id) return;
  const row = document.querySelector('tr[data-row-id="' + cssEscape(id) + '"]');
  if (row) {
    row.classList.add("hist-row-flash");
    row.scrollIntoView({ block: "center", behavior: "smooth" });
    window.setTimeout(() => row.classList.remove("hist-row-flash"), 3000);
  }
  try {
    sessionStorage.removeItem(HIGHLIGHT_KEY);
  } catch (_error) {
    /* ignore */
  }
}

function cssEscape(value) {
  if (window.CSS && typeof window.CSS.escape === "function") return window.CSS.escape(value);
  return String(value).replace(/"/g, '\\"');
}

async function openDetail(row) {
  const panel = document.getElementById("hist-detail");
  if (!panel || !row) return;
  panel.hidden = false;
  panel.replaceChildren(skeleton(4));
  try {
    if (row.type === "draft") {
      const draft = await api("/campaigns/drafts/" + encodeURIComponent(row.id));
      paintDraftDetail(panel, draft);
      return;
    }
    const campaign = await api("/v1/campaigns/" + encodeURIComponent(row.id));
    paintCampaignDetail(panel, campaign);
  } catch (error) {
    panel.replaceChildren(
      errorState("Détail indisponible.", error.message || String(error), () => openDetail(row)),
    );
    toast(error.message || String(error), "error");
  }
}

function paintDraftDetail(panel, draft) {
  panel.replaceChildren();
  const head = document.createElement("div");
  head.className = "hist-detail-head";
  const title = document.createElement("h3");
  title.textContent = "Détail du brouillon";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "btn btn-ghost btn-sm";
  close.textContent = "Fermer";
  close.addEventListener("click", closeDetail);
  head.append(title, close);

  const payload = draft && typeof draft.payload === "object" && draft.payload ? draft.payload : {};
  const versions = Array.isArray(payload.versions) ? payload.versions : [];
  const version = versions[0] && typeof versions[0] === "object" ? versions[0] : {};
  const verdict = payload.verdict && typeof payload.verdict === "object" ? payload.verdict : {};

  const meta = document.createElement("p");
  meta.className = "hint";
  meta.textContent =
    "Auteur : " + (draft.author_email || "—") +
    " · Mis à jour : " + formatLocalDate(draft.updated_at || draft.created_at) +
    " (heure serveur)";

  const brief = sectionBlock("Brief", draft.brief || "—");
  const subject = sectionBlock("Objet", version.subject || "—");
  const body = sectionBlock("Corps", version.body || "—");
  const pushInfo = payload.salesforce_push && typeof payload.salesforce_push === "object"
    ? payload.salesforce_push
    : null;
  const verdictLine = sectionBlock(
    "Verdict du filtre",
    [verdict.headline, verdict.reason].filter(Boolean).join(" — ") ||
      (draft.status === "ready" ? "Prêt · non envoyé" : "—"),
  );
  const pushLine = sectionBlock(
    "Salesforce",
    pushInfo
      ? ("Poussé : " + (pushInfo.pushed || 0) + " Task(s) · pas d'e-mail auto")
      : draft.status === "ready"
        ? "Pas encore poussé. Vous pouvez envoyer ce brouillon vers Salesforce (Tasks)."
        : "—",
  );

  const actions = document.createElement("div");
  actions.className = "hist-detail-actions";
  if (draft.status === "ready" && currentRole() === "admin" && (version.subject || version.body)) {
    const push = document.createElement("button");
    push.type = "button";
    push.className = "btn";
    push.id = "btn-hist-push-sf";
    push.textContent = pushInfo ? "Pousser à nouveau vers Salesforce" : "Pousser vers Salesforce";
    push.addEventListener("click", () => pushDraftToSalesforce(draft, version, push));
    actions.append(push);
  }
  const again = document.createElement("a");
  again.className = "btn" + (actions.childElementCount ? " btn-secondary" : "");
  again.href = "#/campagne/contacts";
  again.textContent = "Continuer une campagne";
  actions.append(again);

  panel.append(head, meta, brief, subject, body, verdictLine, pushLine, actions);
}

async function pushDraftToSalesforce(draft, version, button) {
  if (!draft || !draft.id) {
    toast(oneLineError("Brouillon manquant", "Rechargez l'historique"), "error");
    return;
  }
  if (button) {
    button.disabled = true;
    button.textContent = "Envoi Salesforce…";
  }
  try {
    const data = await api("/v1/crm/push-approved", {
      method: "POST",
      body: JSON.stringify({
        draft_id: draft.id,
        subject: (version && version.subject) || "",
        body: (version && version.body) || "",
      }),
    });
    const pushed = Number(data.pushed) || 0;
    const failed = Number(data.failed) || 0;
    toast(
      "Salesforce : " + pushed + " Task" + (pushed > 1 ? "s" : "") +
        (failed ? " · " + failed + " échec(s)" : "") +
        " · pas d'e-mail auto",
    );
    const refreshed = await api("/campaigns/drafts/" + encodeURIComponent(draft.id));
    const panel = document.getElementById("hist-detail");
    if (panel) paintDraftDetail(panel, refreshed);
  } catch (error) {
    toast(oneLineError(error.message || String(error), "Vérifiez le token Salesforce"), "error");
    if (button) {
      button.disabled = false;
      button.textContent = "Pousser vers Salesforce";
    }
  }
}

function paintCampaignDetail(panel, campaign) {
  panel.replaceChildren();
  const head = document.createElement("div");
  head.className = "hist-detail-head";
  const title = document.createElement("h3");
  title.textContent = "Détail de la campagne";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "btn btn-ghost btn-sm";
  close.textContent = "Fermer";
  close.addEventListener("click", closeDetail);
  head.append(title, close);

  const status = normalizeStatus(campaign.status || "approved");
  const meta = document.createElement("p");
  meta.className = "hint";
  meta.textContent =
    "Statut : " + statusLabel(status) +
    " · Créée : " + formatLocalDate(campaign.created_at) +
    " · Non envoyée";

  const name = sectionBlock("Nom", campaign.campaign_name || campaign.name || "—");
  const segment = sectionBlock("Segment", campaign.segment || "—");
  const channel = sectionBlock("Canal", campaign.channel || "—");
  const risk = sectionBlock(
    "Risque",
    campaign.risk_score == null ? "—" : String(campaign.risk_score) + " / 100",
  );
  const engage = sectionBlock(
    "Engagement (démo)",
    "Préparés " + formatMetric(campaign.sends) +
      " · Délivrés " + formatMetric(campaign.delivered) +
      " · Ouvertures " + formatMetric(campaign.opens) +
      " · Clics " + formatMetric(campaign.clicks),
  );
  const note = sectionBlock(
    "Rappel",
    status === "blocked"
      ? "Bloquée par le filtre. Aucun message n’est envoyé."
      : status === "needs_review"
        ? "À relire : du contenu sensible a été détecté. Validez ou corrigez dans Campagne → Valider."
        : "Campagne préparée. Rien n’est envoyé sans validation humaine.",
  );

  const actions = document.createElement("div");
  actions.className = "hist-detail-actions";
  const openFlow = document.createElement("a");
  openFlow.className = "btn";
  openFlow.href = status === "needs_review" || status === "blocked" ? "#/campagne/valider" : "#/campagne/contacts";
  openFlow.textContent = "Ouvrir le parcours Campagne";
  actions.append(openFlow);

  panel.append(head, meta, name, segment, channel, risk, engage, note, actions);
}

function formatMetric(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return String(value);
}

function sectionBlock(label, text) {
  const wrap = document.createElement("section");
  wrap.className = "hist-detail-block";
  const h = document.createElement("h4");
  h.textContent = label;
  const p = document.createElement("p");
  p.textContent = text;
  wrap.append(h, p);
  return wrap;
}

function closeDetail() {
  const panel = document.getElementById("hist-detail");
  if (!panel) return;
  panel.hidden = true;
  panel.replaceChildren();
}

function formatLocalDate(iso) {
  if (!iso) return "—";
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return String(iso);
  try {
    return new Intl.DateTimeFormat("fr-FR", {
      dateStyle: "short",
      timeStyle: "short",
    }).format(new Date(ms));
  } catch (_error) {
    return String(iso);
  }
}
