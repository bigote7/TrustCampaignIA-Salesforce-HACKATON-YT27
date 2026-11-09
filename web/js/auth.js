import { setText } from "./ui.js";

let accessToken = null;
let organizationName = "";
let email = "";
let role = "";
let expireMessage = "";

export function token() {
  return accessToken;
}

export function currentRole() {
  return role;
}

export function isAuthed() {
  return Boolean(accessToken);
}

export function identity() {
  return { organizationName, email, role };
}

export function setSession(data) {
  accessToken = data.access_token;
  organizationName = data.tenant_name || "";
  email = data.email || "";
  role = data.role || "";
  expireMessage = "";
  document.body.classList.toggle("role-member", role !== "admin");
  paintChrome();
}

export function clearSession() {
  accessToken = null;
  organizationName = "";
  email = "";
  role = "";
  document.body.classList.remove("role-member");
  paintChrome();
}

export function expireSession(message) {
  expireMessage = message || "";
  clearSession();
  showLoginScreen();
  if (location.hash !== "#/login") {
    location.hash = "#/login";
    return;
  }
  const shown = takeExpireMessage();
  if (shown) setText("out-login", shown, "error");
}

export function takeExpireMessage() {
  const message = expireMessage;
  expireMessage = "";
  return message;
}

export function paintChrome() {
  const org = document.getElementById("org-name");
  const user = document.getElementById("user-email");
  const roleNode = document.getElementById("user-role");
  if (org) org.textContent = organizationName;
  if (user) user.textContent = email;
  if (roleNode) roleNode.textContent = role;
}

export function showLoginScreen() {
  const login = document.getElementById("login-screen");
  const app = document.getElementById("app-screen");
  login.hidden = false;
  login.removeAttribute("aria-hidden");
  app.hidden = true;
  app.setAttribute("aria-hidden", "true");
  document.body.classList.remove("nav-open");
  const password = document.getElementById("login-password");
  if (password) password.value = "";
}

export function showAppScreen() {
  const login = document.getElementById("login-screen");
  const app = document.getElementById("app-screen");
  login.hidden = true;
  login.setAttribute("aria-hidden", "true");
  app.hidden = false;
  app.removeAttribute("aria-hidden");
  const out = document.getElementById("out-login");
  if (out) {
    out.replaceChildren();
    out.className = "out";
  }
  paintChrome();
}

export function bindAuth() {
  const form = document.getElementById("login-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const loginEmail = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;
    const button = document.getElementById("btn-login");
    if (!loginEmail || !password) {
      setText("out-login", "Saisissez e-mail et mot de passe.", "error");
      return;
    }
    button.disabled = true;
    setText("out-login", "Connexion…", "wait");
    try {
      const { api } = await import("./api.js");
      const data = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: loginEmail, password: password }),
      });
      setSession(data);
      location.hash = "#/dashboard";
    } catch (error) {
      setText("out-login", error.message || String(error), "error");
    } finally {
      button.disabled = false;
    }
  });

  document.getElementById("btn-logout").addEventListener("click", () => {
    clearSession();
    location.hash = "#/login";
  });
}
