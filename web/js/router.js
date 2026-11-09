import { isAuthed, showAppScreen, showLoginScreen, takeExpireMessage } from "./auth.js";
import { markNav, setText } from "./ui.js";
import { render as renderDashboard } from "./views/dashboard.js";
import { render as renderScan } from "./views/scan.js";
import { render as renderCampaigns } from "./views/campaigns.js";
import { render as renderCampaignNew } from "./views/campaign_new.js";
import { render as renderTargeting } from "./views/targeting.js";
import { render as renderHistory } from "./views/history.js";
import { render as renderContacts } from "./views/contacts.js";
import { render as renderImports } from "./views/imports.js";

const routes = {
  "/login": { public: true },
  "/dashboard": { render: renderDashboard },
  "/scan": { render: renderScan },
  "/campaigns": { render: renderCampaigns },
  "/campaigns/new": { render: renderCampaignNew },
  "/targeting": { render: renderTargeting },
  "/history": { render: renderHistory },
  "/contacts": { render: renderContacts },
  "/imports": { render: renderImports },
};

function currentPath() {
  const raw = (location.hash || "").replace(/^#/, "");
  if (!raw || raw === "/") return "/dashboard";
  return raw.startsWith("/") ? raw : "/" + raw;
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
  showAppScreen();
  const route = routes[path] || routes["/dashboard"];
  if (!routes[path]) location.hash = "#/dashboard";
  const nav = path.startsWith("/campaigns") ? "/campaigns" : (routes[path] ? path : "/dashboard");
  markNav(nav);
  const view = document.getElementById("view");
  route.render(view);
  view.focus({ preventScroll: true });
}
