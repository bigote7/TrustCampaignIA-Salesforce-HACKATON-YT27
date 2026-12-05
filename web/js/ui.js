const STATUS = { approved: "Approuvé", needs_review: "À relire", blocked: "Bloqué" };
const THEME_KEY = "theme";

export function applyStoredTheme() {
  const stored = sessionStorage.getItem(THEME_KEY);
  // Stitch / Kickoff : thème clair par défaut (or + bandeau Mode sûr).
  const theme = stored === "dark" || stored === "light" ? stored : "light";
  document.documentElement.setAttribute("data-theme", theme);
}

export function toggleTheme() {
  const stored = document.documentElement.getAttribute("data-theme");
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const current = stored || (prefersDark ? "dark" : "light");
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  sessionStorage.setItem(THEME_KEY, next);
}

export function statusBadge(status) {
  const code = normalizeStatus(status);
  const label = STATUS[code] || status || "";
  const span = document.createElement("span");
  span.className = "badge " + (code || "");
  span.textContent = label;
  return span;
}

export function normalizeStatus(status) {
  const raw = String(status || "").toLowerCase();
  if (raw === "approved" || raw === "ok" || raw === "ready") return "approved";
  if (raw === "needs_review" || raw === "warn" || raw === "draft") return "needs_review";
  if (raw === "blocked" || raw === "block" || raw === "failed") return "blocked";
  return raw;
}

export function oneLine(text) {
  return String(text || "").replace(/\s+/g, " ").trim();
}

export function oneLineError(message, fix) {
  const base = oneLine(message) || "Erreur";
  return fix ? base + " — " + oneLine(fix) : base;
}

export function nextStepButton(onClick, label) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn";
  button.textContent = label || "Étape suivante →";
  button.addEventListener("click", onClick);
  return button;
}

export function setText(id, text, cls) {
  const node = document.getElementById(id);
  if (!node) return;
  node.className = "out" + (cls ? " " + cls : "");
  node.replaceChildren();
  node.textContent = text || "";
}

export function setOut(id, parts, cls) {
  const node = document.getElementById(id);
  if (!node) return;
  node.className = "out" + (cls ? " " + cls : "");
  node.replaceChildren();
  const items = Array.isArray(parts) ? parts : [parts];
  items.forEach((part) => {
    if (part == null || part === "") return;
    if (typeof part === "string") node.append(document.createTextNode(part));
    else node.append(part);
  });
}

export function wait(id, message) {
  setText(id, message, "wait");
}

export function fail(id, error) {
  setText(id, error && error.message ? error.message : String(error), "error");
}

export function findings(items) {
  if (!items || !items.length) return "Aucun signal.";
  return items.slice(0, 6).map((item) => {
    return "- [" + (item.severity || "") + "] " + (item.code || "") + " — " + (item.message || "");
  }).join("\n");
}

export function emptyState(title, detail) {
  const wrap = document.createElement("div");
  wrap.className = "empty";
  const strong = document.createElement("strong");
  strong.textContent = title;
  wrap.append(strong);
  if (detail) {
    const p = document.createElement("p");
    p.textContent = detail;
    wrap.append(p);
  }
  return wrap;
}

export function emptyActions(...nodes) {
  const row = document.createElement("div");
  row.className = "welcome-actions";
  nodes.filter(Boolean).forEach((node) => row.append(node));
  return row;
}

export function feedbackBlock({ message, status, onNext, nextLabel, error, fix }) {
  const wrap = document.createElement("div");
  wrap.className = "feedback";
  if (error) {
    const line = document.createElement("p");
    line.className = "feedback-error";
    line.textContent = oneLineError(error, fix);
    wrap.append(line);
    return wrap;
  }
  const row = document.createElement("div");
  row.className = "feedback-row";
  if (message) {
    const line = document.createElement("p");
    line.className = "feedback-message";
    line.textContent = oneLine(message);
    row.append(line);
  }
  if (status) row.append(statusBadge(status));
  wrap.append(row);
  if (typeof onNext === "function") {
    wrap.append(emptyActions(nextStepButton(onNext, nextLabel)));
  }
  return wrap;
}

export function errorState(title, detail, onRetry) {
  const wrap = emptyState(title, detail);
  if (typeof onRetry !== "function") return wrap;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-secondary";
  button.textContent = "Réessayer";
  button.addEventListener("click", onRetry);
  wrap.append(button);
  return wrap;
}

export function skeleton(lines) {
  const wrap = document.createElement("div");
  wrap.className = "skeleton";
  wrap.setAttribute("aria-busy", "true");
  wrap.setAttribute("aria-label", "Chargement");
  for (let index = 0; index < (lines || 4); index += 1) {
    const line = document.createElement("div");
    line.className = "skeleton-line";
    wrap.append(line);
  }
  return wrap;
}

export function renderTable(id, headers, rows, onRow) {
  const node = document.getElementById(id);
  node.className = "out";
  node.replaceChildren();
  if (!rows.length) {
    node.textContent = "Aucune donnée.";
    return;
  }
  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");
  table.className = "data-table";
  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  const state = { column: -1, dir: 1 };
  headers.forEach((label, column) => {
    const th = document.createElement("th");
    th.textContent = label;
    th.tabIndex = 0;
    th.setAttribute("role", "button");
    th.setAttribute("aria-label", "Trier par " + label);
    const sort = () => {
      if (state.column === column) state.dir *= -1;
      else {
        state.column = column;
        state.dir = 1;
      }
      const ordered = rows.map((cells, index) => ({ cells, index })).sort((left, right) => {
        const a = left.cells[column];
        const b = right.cells[column];
        const aText = cellSortValue(a);
        const bText = cellSortValue(b);
        if (aText < bText) return -1 * state.dir;
        if (aText > bText) return 1 * state.dir;
        return 0;
      });
      drawBody(tbody, ordered, onRow);
    };
    th.addEventListener("click", sort);
    th.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        sort();
      }
    });
    headRow.appendChild(th);
  });
  thead.appendChild(headRow);
  table.appendChild(thead);
  const tbody = document.createElement("tbody");
  drawBody(tbody, rows.map((cells, index) => ({ cells, index })), onRow);
  table.appendChild(tbody);
  wrap.appendChild(table);
  node.appendChild(wrap);
}

function cellSortValue(cell) {
  if (cell && typeof cell === "object" && "text" in cell) return String(cell.text ?? "").toLowerCase();
  return String(cell ?? "").toLowerCase();
}

function drawBody(tbody, ordered, onRow) {
  tbody.replaceChildren();
  ordered.forEach((row) => {
    const tr = document.createElement("tr");
    row.cells.forEach((cell) => {
      const td = document.createElement("td");
      if (cell && typeof cell === "object" && cell.node) {
        td.append(cell.node);
      } else {
        td.textContent = cell == null ? "—" : String(cell);
      }
      tr.appendChild(td);
    });
    if (onRow) {
      tr.tabIndex = 0;
      tr.addEventListener("click", () => onRow(row.index));
      tr.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onRow(row.index);
        }
      });
    }
    tbody.appendChild(tr);
  });
}

export function toast(message, kind) {
  const stack = document.getElementById("toast-stack");
  if (!stack) return;
  const node = document.createElement("div");
  node.className = "toast" + (kind === "error" ? " error" : "");
  node.textContent = oneLine(message);
  stack.append(node);
  window.setTimeout(() => node.remove(), 4000);
}

export function openModal({ title, body, labelledBy }) {
  closeModal();
  const root = document.getElementById("modal-root");
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  const dialog = document.createElement("div");
  dialog.className = "modal";
  dialog.setAttribute("role", "dialog");
  dialog.setAttribute("aria-modal", "true");
  const heading = document.createElement("h2");
  heading.id = labelledBy || "modal-title";
  heading.textContent = title || "";
  dialog.setAttribute("aria-labelledby", heading.id);
  dialog.append(heading);
  if (typeof body === "string") {
    const p = document.createElement("p");
    p.textContent = body;
    dialog.append(p);
  } else if (body) {
    dialog.append(body);
  }
  const close = document.createElement("button");
  close.type = "button";
  close.className = "btn btn-secondary";
  close.textContent = "Fermer";
  close.addEventListener("click", closeModal);
  dialog.append(close);
  backdrop.append(dialog);
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) closeModal();
  });
  root.append(backdrop);
  const previous = document.activeElement;
  root._restoreFocus = previous;
  close.focus();
  document.addEventListener("keydown", onModalKey);
}

function onModalKey(event) {
  if (event.key === "Escape") {
    event.preventDefault();
    closeModal();
  }
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (!root) return;
  document.removeEventListener("keydown", onModalKey);
  const restore = root._restoreFocus;
  root.replaceChildren();
  if (restore && typeof restore.focus === "function") restore.focus();
}

export function mountTemplate(id, target) {
  const template = document.getElementById(id);
  const view = target || document.getElementById("view");
  view.replaceChildren();
  view.append(template.content.cloneNode(true));
  return view;
}

export function bindFillButtons(root) {
  root.querySelectorAll("[data-fill]").forEach((button) => {
    button.addEventListener("click", () => {
      document.getElementById(button.getAttribute("data-fill")).value = button.getAttribute("data-text");
    });
  });
}

export function bindChrome() {
  applyStoredTheme();
  document.getElementById("btn-theme").addEventListener("click", toggleTheme);
  const menu = document.getElementById("btn-menu");
  const backdrop = document.getElementById("sidebar-backdrop");
  const closeNav = () => {
    document.body.classList.remove("nav-open");
    menu.setAttribute("aria-expanded", "false");
    backdrop.hidden = true;
  };
  menu.addEventListener("click", () => {
    const open = !document.body.classList.contains("nav-open");
    document.body.classList.toggle("nav-open", open);
    menu.setAttribute("aria-expanded", open ? "true" : "false");
    backdrop.hidden = !open;
  });
  backdrop.addEventListener("click", closeNav);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeNav();
  });
  document.querySelectorAll(".nav a").forEach((link) => {
    link.addEventListener("click", closeNav);
  });
}

export function markNav(path) {
  document.querySelectorAll(".nav a").forEach((link) => {
    const current = link.getAttribute("data-route") === path;
    if (current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}
