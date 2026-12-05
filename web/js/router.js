import { isAuthed, showAppScreen, showLoginScreen, takeExpireMessage } from "./auth.js";
import { markNav, setText } from "./ui.js";
import { render as renderDashboard } from "./views/dashboard.js";
import { render as renderFlow } from "./views/flow.js";
import { render as renderHistory } from "./views/history.js";

const ALIASES = {
  "/scan": "/campagne/contacts",
  "/campaigns": "/campagne/contacts",
  "/campaigns/new": "/campagne/contacts",
  "/targeting": "/campagne/contacts",
  "/contacts": "/campagne/contacts",
  "/imports": "/campagne/contacts",
};

const routes = {
  "/login": { public: true },
  "/dashboard": { render: renderDashboard },
  "/campagne": { render: renderFlow },
  "/campagne/contacts": { render: renderFlow },
  "/campagne/cibler": { render: renderFlow },
  "/campagne/valider": { render: renderFlow },
  "/history": { render: renderHistory },
};

let lastKey = "";

function currentPath() {
  const raw = (location.hash || "").replace(/^#/, "");
  if (!raw || raw === "/") return "/dashboard";
  return raw.startsWith("/") ? raw : "/" + raw;
}

function resolveRoute(path) {
  const lower = String(path || "").toLowerCase();
  // Toute URL /campagne… reste dans le parcours (jamais de chute vers le dashboard).
  if (lower === "/campagne" || lower.startsWith("/campagne/")) {
    return { nav: "/campagne", render: renderFlow };
  }
  if (routes[path]) {
    return { nav: path, render: routes[path].render, public: routes[path].public };
  }
  return null;
}

export function startRouter() {
  window.addEventListener("hashchange", sync);
  document.querySelectorAll(".nav a[href^='#']").forEach((link) => {
    link.addEventListener("click", (event) => {
      const href = link.getAttribute("href") || "";
      if (!href) return;
      event.preventDefault();
      go(href, true);
    });
  });
  sync();
}

/** Navigation cockpit : un second clic sur la même entrée relance l'écran. */
export function go(hash, force) {
  const target = hash.charAt(0) === "#" ? hash : "#" + hash;
  if (force) lastKey = "";
  if (location.hash === target) {
    sync();
    return;
  }
  location.hash = target;
}

function sync() {
  const path = currentPath();
  if (!isAuthed()) {
    showLoginScreen();
    if (location.hash !== "#/login") location.hash = "#/login";
    const message = takeExpireMessage();
    if (message) setText("out-login", message, "error");
    return;
  }
  if (path === "/login") {
    location.hash = "#/dashboard";
    return;
  }
  if (ALIASES[path]) {
    location.hash = "#" + ALIASES[path];
    return;
  }
  showAppScreen();
  const resolved = resolveRoute(path);
  if (!resolved || !resolved.render) {
    const lower = String(path || "").toLowerCase();
    const target =
      lower.indexOf("campagne") >= 0 || lower === "/contacts" || lower.indexOf("contact") >= 0
        ? "#/campagne/contacts"
        : "#/dashboard";
    if (location.hash !== target) {
      location.hash = target;
      return;
    }
    markNav("/dashboard");
    paintView("/dashboard", routes["/dashboard"].render);
    return;
  }
  markNav(resolved.nav);
  paintView(path, resolved.render);
}

function paintView(key, render) {
  // Le dashboard ne doit pas se remonter en boucle ; Campagne se repeint à chaque étape.
  if (key === lastKey && key === "/dashboard") return;
  lastKey = key;
  const view = document.getElementById("view");
  render(view);
}
