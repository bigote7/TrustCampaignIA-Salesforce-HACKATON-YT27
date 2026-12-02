import { api } from "./api.js";
import { currentRole } from "./auth.js";
import { toast } from "./ui.js";

const FINAL_MSG = "Rien n'est envoyé sans validation humaine.";

let running = false;
let timers = [];
let phase = "";
let startedAt = 0;

export function getDemoPhase() {
  return running ? phase : "";
}

export function isDemoRunning() {
  return running;
}

export function stopJuryDemo() {
  timers.forEach((id) => window.clearTimeout(id));
  timers = [];
  running = false;
  phase = "";
  removeDemoChrome();
}

export async function startJuryDemo() {
  if (currentRole() !== "admin") {
    toast("Démo réservée aux administrateurs.", "error");
    return;
  }
  stopJuryDemo();
  running = true;
  startedAt = Date.now();
  phase = "kpi";
  paintDemoChrome("Démo 0–10 s · données");

  try {
    await api("/demo/load", { method: "POST" });
    toast("Données d'exemple chargées");
    await goHash("#/dashboard", true);
  } catch (error) {
    toast(error.message || String(error), "error");
    stopJuryDemo();
    return;
  }

  schedule(10000, async () => {
    phase = "contacts";
    paintDemoChrome("Démo 10–25 s · contacts");
    await goHash("#/campagne/contacts", true);
    window.dispatchEvent(new CustomEvent("tc-demo", { detail: { phase: "contacts" } }));
  });

  schedule(15000, async () => {
    phase = "target";
    paintDemoChrome("Démo · ciblage");
    await goHash("#/campagne/cibler", true);
    window.dispatchEvent(new CustomEvent("tc-demo", { detail: { phase: "target" } }));
  });

  schedule(25000, async () => {
    phase = "blocked";
    paintDemoChrome("Démo 25–45 s · filtre");
    await goHash("#/campagne/valider", true);
    window.dispatchEvent(new CustomEvent("tc-demo", { detail: { phase: "blocked" } }));
  });

  schedule(45000, async () => {
    phase = "history";
    paintDemoChrome("Démo 45–60 s · historique");
    await goHash("#/history", true);
    window.dispatchEvent(new CustomEvent("tc-demo", { detail: { phase: "history" } }));
  });

  schedule(55000, () => {
    paintDemoChrome(FINAL_MSG);
    toast(FINAL_MSG);
    window.dispatchEvent(new CustomEvent("tc-demo", { detail: { phase: "finale", message: FINAL_MSG } }));
  });

  schedule(60000, () => {
    stopJuryDemo();
  });
}

function schedule(ms, fn) {
  timers.push(window.setTimeout(() => {
    if (!running) return;
    Promise.resolve(fn()).catch((error) => {
      toast(error.message || String(error), "error");
    });
  }, ms));
}

async function goHash(hash, forceRender) {
  const same = location.hash === hash;
  if (!same) {
    location.hash = hash;
    await wait(80);
    return;
  }
  if (!forceRender) return;
  const view = document.getElementById("view");
  if (!view) return;
  if (hash === "#/dashboard") {
    const mod = await import("./views/dashboard.js");
    mod.render(view);
  } else if (hash === "#/campagne" || hash.indexOf("#/campagne/") === 0) {
    const mod = await import("./views/flow.js");
    mod.render(view);
  } else if (hash === "#/history") {
    const mod = await import("./views/history.js");
    mod.render(view);
  }
}

function wait(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function paintDemoChrome(label) {
  let bar = document.getElementById("demo-chrome");
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "demo-chrome";
    bar.className = "demo-chrome";
    bar.setAttribute("role", "status");
    document.body.append(bar);
  }
  bar.replaceChildren();
  const text = document.createElement("p");
  text.className = "demo-chrome-text";
  text.textContent = label;
  const skip = document.createElement("button");
  skip.type = "button";
  skip.className = "btn btn-secondary btn-sm";
  skip.textContent = "Arrêter";
  skip.addEventListener("click", stopJuryDemo);
  const elapsed = document.createElement("span");
  elapsed.className = "demo-chrome-time";
  elapsed.textContent = Math.min(60, Math.round((Date.now() - startedAt) / 1000)) + " s";
  bar.append(text, elapsed, skip);
}

function removeDemoChrome() {
  const bar = document.getElementById("demo-chrome");
  if (bar) bar.remove();
  const finale = document.getElementById("demo-finale");
  if (finale) finale.remove();
}
