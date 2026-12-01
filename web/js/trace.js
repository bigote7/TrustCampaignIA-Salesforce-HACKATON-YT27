export function paintTrace(rootId, payload, options) {
  const root = typeof rootId === "string" ? document.getElementById(rootId) : rootId;
  if (!root) return;
  root.replaceChildren();
  const steps = payload && Array.isArray(payload.steps) ? payload.steps : [];
  const verdict = payload && payload.verdict;
  if (!steps.length) {
    root.hidden = true;
    return;
  }
  root.hidden = false;
  if (verdict) {
    const banner = document.createElement("div");
    banner.className = "pipeline-verdict pipeline-" + (verdict.status || "ok");
    banner.setAttribute("aria-live", "polite");
    banner.tabIndex = 0;
    const headline = document.createElement("p");
    headline.className = "pipeline-headline";
    const tone = verdict.status || "ok";
    const icon = tone === "block" ? "✕ " : tone === "warn" ? "⚠ " : "✓ ";
    headline.textContent = icon + (verdict.headline || "");
    const reason = document.createElement("p");
    reason.className = "pipeline-reason";
    reason.textContent = verdict.reason || "";
    banner.append(headline, reason);
    if (options && options.approvedMeta) {
      const meta = document.createElement("p");
      meta.className = "pipeline-approved-meta";
      meta.textContent = options.approvedMeta;
      banner.append(meta);
    }
    const suggestion = paintSuggestion(payload && payload.suggestion, options && options.onApplyFix);
    if (suggestion) banner.append(suggestion);
    root.append(banner);
  }
  const list = document.createElement("ol");
  list.className = "pipeline-list";
  list.setAttribute("role", "list");
  list.setAttribute("aria-label", "Fil d’étapes");
  const buttons = [];
  steps.forEach((step, index) => {
    const item = document.createElement("li");
    item.className = "pipeline-step pipeline-" + (step.status || "ok");
    item.setAttribute("role", "listitem");
    const mark = document.createElement("span");
    mark.className = "pipeline-mark";
    mark.textContent = step.mark || "";
    mark.setAttribute("aria-hidden", "true");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pipeline-step-btn";
    button.dataset.traceIndex = String(index);
    const head = document.createElement("div");
    head.className = "pipeline-head";
    const title = document.createElement("strong");
    title.className = "pipeline-title";
    title.textContent = step.title || "";
    const label = document.createElement("span");
    label.className = "pipeline-status-label";
    label.textContent = step.status_label || "";
    head.append(title, label);
    button.append(head);
    if (step.id === "audience") {
      button.append(paintAudienceStep(payload && payload.audience, step.sentence || ""));
    } else {
      const sentence = document.createElement("p");
      sentence.className = "pipeline-sentence";
      sentence.textContent = step.sentence || "";
      button.append(sentence);
    }
    button.setAttribute(
      "aria-label",
      [step.title, step.status_label, step.sentence].filter(Boolean).join(" — "),
    );
    item.append(mark, button);
    list.append(item);
    buttons.push(button);
  });
  list.addEventListener("keydown", (event) => onTraceKey(event, buttons));
  root.append(list);
}

function paintAudienceStep(audience, fullSentence) {
  const wrap = document.createElement("div");
  wrap.className = "audience-compact";
  const selected = Number(audience && audience.selected_count) || 0;
  const pool = Number((audience && (audience.pool || audience.total)) || 0) || 0;
  const line = document.createElement("p");
  line.className = "pipeline-sentence";
  line.textContent = pool > 0 ? selected + " / " + pool + " retenus" : fullSentence;
  wrap.append(line);
  if (pool > 0) {
    const pct = Math.max(0, Math.min(100, Math.round((selected / pool) * 100)));
    const bar = document.createElement("div");
    bar.className = "audience-bar";
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-valuemin", "0");
    bar.setAttribute("aria-valuemax", "100");
    bar.setAttribute("aria-valuenow", String(pct));
    bar.setAttribute("aria-label", selected + " retenus sur " + pool);
    const fill = document.createElement("span");
    fill.className = "audience-bar-fill";
    fill.style.width = pct + "%";
    bar.append(fill);
    wrap.append(bar);
  }
  if (fullSentence) {
    const details = document.createElement("details");
    details.className = "flow-details audience-details";
    const summary = document.createElement("summary");
    summary.textContent = "Détails";
    const detail = document.createElement("p");
    detail.className = "hint";
    detail.textContent = fullSentence;
    details.append(summary, detail);
    wrap.append(details);
  }
  return wrap;
}

function onTraceKey(event, buttons) {
  if (!buttons.length) return;
  const current = buttons.indexOf(event.target);
  if (current < 0) return;
  let next = -1;
  if (event.key === "ArrowDown" || event.key === "ArrowRight") next = Math.min(buttons.length - 1, current + 1);
  if (event.key === "ArrowUp" || event.key === "ArrowLeft") next = Math.max(0, current - 1);
  if (event.key === "Home") next = 0;
  if (event.key === "End") next = buttons.length - 1;
  if (next < 0 || next === current) return;
  event.preventDefault();
  buttons[next].focus();
}

function paintSuggestion(suggestion, onApplyFix) {
  if (!suggestion || !suggestion.text) return null;
  const wrap = document.createElement("div");
  wrap.className = "pipeline-fix";
  const intro = document.createElement("p");
  intro.className = "pipeline-fix-label";
  intro.textContent = "Version corrigée";
  const quote = document.createElement("p");
  quote.className = "pipeline-fix-text";
  quote.textContent = suggestion.text;
  wrap.append(intro, quote);
  const changes = Array.isArray(suggestion.changes) ? suggestion.changes : [];
  if (changes.length) {
    const list = document.createElement("ul");
    list.className = "pipeline-fix-changes";
    list.setAttribute("aria-label", "Détail des corrections");
    changes.forEach((line) => {
      const item = document.createElement("li");
      item.textContent = line;
      list.append(item);
    });
    wrap.append(list);
  }
  if (typeof onApplyFix === "function") {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm";
    button.textContent = "Utiliser la version corrigée";
    button.addEventListener("click", () => onApplyFix(suggestion.text));
    wrap.append(button);
  }
  return wrap;
}
