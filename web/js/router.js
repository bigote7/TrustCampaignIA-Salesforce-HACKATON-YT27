import { isAuthed, showAppScreen, showLoginScreen, takeExpireMessage } from "./auth.js";
import { markNav, setText } from "./ui.js";
import { render as renderDashboard } from "./views/dashboard.js";
import { render as renderFlow } from "./views/flow.js";
import { render as renderHistory } from "./views/history.js";

const ALIASES = {
  "/scan": "/campagne",
  "/campaigns": "/campagne",
  "/campaigns/new": "/campagne",
  "/targeting": "/campagne",
  "/contacts": "/campagne",
  "/imports": "/campagne",
};

const routes = {
  "/login": { public: true },
  "/dashboard": { render: renderDashboard },
  "/campagne": { render: renderFlow },
  "/history": { render: renderHistory },
};

function currentPath() {
  const raw = (location.hash || "").replace(/^#/, "");
  if (!raw || raw === "/") return "/dashboard";
  return raw.startsWith("/") ? raw : "/" + raw;
}

function resolveRoute(path) {
  if (path === "/campagne" || path.startsWith("/campagne/")) {
    return { nav: "/campagne", render: renderFlow };
  }
  if (routes[path]) {
    return { nav: path, render: routes[path].render, public: routes[path].public };
  }
  return null;
}

export function startRouter() {
  window.addEventListener("hashchange", sync);
  sync();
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
    location.hash = "#/dashboard";
    markNav("/dashboard");
    const view = document.getElementById("view");
    routes["/dashboard"].render(view);
    view.focus({ preventScroll: true });
    return;
  }
  markNav(resolved.nav);
  const view = document.getElementById("view");
  resolved.render(view);
  view.focus({ preventScroll: true });
}
