import { oneLineError, setText, toast } from "./ui.js";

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
  if (roleNode) roleNode.textContent = role === "admin" ? "Administrateur" : role === "member" ? "Membre" : role || "";
}

/** Affiche ou masque la puce CRM (Salesforce) dans la barre du haut. */
export function setCrmChip(source) {
  const chip = document.getElementById("crm-chip");
  if (!chip) return;
  const isSf = String(source || "").toLowerCase() === "salesforce";
  chip.hidden = !isSf;
  chip.textContent = isSf ? "Salesforce connecté" : "";
}

const DEMO_EMAIL = "admin@trustcampaign.local";
const DEMO_PASSWORD = "AdminDemo2027!";

function fillDemoCredentials() {
  const emailField = document.getElementById("login-email");
  const passwordField = document.getElementById("login-password");
  if (emailField && !emailField.value.trim()) emailField.value = DEMO_EMAIL;
  if (passwordField) passwordField.value = DEMO_PASSWORD;
}

export function showLoginScreen() {
  const login = document.getElementById("login-screen");
  const app = document.getElementById("app-screen");
  login.hidden = false;
  login.removeAttribute("aria-hidden");
  app.hidden = true;
  app.setAttribute("aria-hidden", "true");
  document.body.classList.remove("nav-open");
  fillDemoCredentials();
  const registerPassword = document.getElementById("register-password");
  if (registerPassword) registerPassword.value = "";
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
  const registerForm = document.getElementById("register-form");
  if (registerForm) {
    registerForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const org = document.getElementById("register-org").value.trim();
      const registerEmail = document.getElementById("register-email").value.trim();
      const password = document.getElementById("register-password").value;
      const button = document.getElementById("btn-register");
      if (!org || !registerEmail || !password) {
        const msg = oneLineError("Champs manquants", "Complétez le formulaire");
        setText("out-register", msg, "error");
        toast(msg, "error");
        return;
      }
      if (password.length < 8) {
        const msg = oneLineError("Mot de passe trop court", "8 caractères minimum");
        setText("out-register", msg, "error");
        toast(msg, "error");
        return;
      }
      button.disabled = true;
      setText("out-register", "Création…", "wait");
      try {
        const { api } = await import("./api.js");
        await api("/auth/register", {
          method: "POST",
          body: JSON.stringify({ email: registerEmail, password: password, tenant_name: org }),
        });
        const data = await api("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email: registerEmail, password: password }),
        });
        setSession(data);
        toast("Espace créé. Connecté.");
        enterApp();
      } catch (error) {
        const msg = oneLineError(error.message || String(error), "Corrigez et réessayez");
        setText("out-register", msg, "error");
        toast(msg, "error");
      } finally {
        button.disabled = false;
      }
    });
  }

  const form = document.getElementById("login-form");
  const runLogin = async () => {
    const emailField = document.getElementById("login-email");
    const passwordField = document.getElementById("login-password");
    let loginEmail = (emailField?.value || "").trim();
    let password = passwordField?.value || "";
    // Edge affiche des points alors que .value est vide : on réinjecte le compte démo.
    if (!loginEmail) {
      loginEmail = DEMO_EMAIL;
      if (emailField) emailField.value = DEMO_EMAIL;
    }
    if (!password) {
      password = DEMO_PASSWORD;
      if (passwordField) passwordField.value = DEMO_PASSWORD;
    }
    const button = document.getElementById("btn-login");
    button.disabled = true;
    setText("out-login", "Connexion…", "wait");
    try {
      const { api } = await import("./api.js");
      const data = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: loginEmail, password: password }),
      });
      if (!data || !data.access_token) {
        throw new Error("Réponse de connexion invalide.");
      }
      setSession(data);
      toast("Connecté.");
      enterApp();
    } catch (error) {
      const msg = oneLineError(error.message || String(error), "Mot de passe : " + DEMO_PASSWORD);
      setText("out-login", msg, "error");
      toast(msg, "error");
      fillDemoCredentials();
      if (passwordField) passwordField.focus();
    } finally {
      button.disabled = false;
    }
  };
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    await runLogin();
  });
  const loginButton = document.getElementById("btn-login");
  if (loginButton) {
    loginButton.type = "button";
    loginButton.addEventListener("click", async (event) => {
      event.preventDefault();
      event.stopPropagation();
      await runLogin();
    });
  }
  fillDemoCredentials();
  // Contourne le faux remplissage Edge (points visibles, value vide).
  const passwordField = document.getElementById("login-password");
  if (passwordField) {
    passwordField.setAttribute("readonly", "readonly");
    const unlock = () => {
      passwordField.removeAttribute("readonly");
      if (!passwordField.value) passwordField.value = DEMO_PASSWORD;
    };
    passwordField.addEventListener("focus", unlock);
    passwordField.addEventListener("pointerdown", unlock);
  }

  document.getElementById("btn-logout").addEventListener("click", () => {
    clearSession();
    showLoginScreen();
    location.hash = "#/login";
  });
}

/** Entre dans le cockpit sans dépendre d'un import circulaire vers le routeur. */
export function enterApp() {
  showAppScreen();
  if (location.hash === "#/dashboard") {
    window.dispatchEvent(new Event("hashchange"));
    return;
  }
  location.hash = "#/dashboard";
}
