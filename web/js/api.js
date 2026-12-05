import { token, expireSession } from "./auth.js";

export function apiMessage(data, status) {
  if (!data) return "Erreur " + status;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail[0] && data.detail[0].msg) return data.detail[0].msg;
  return data.error || "Erreur " + status;
}

export async function api(path, options) {
  options = options || {};
  const headers = Object.assign({}, options.headers || {});
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const accessToken = token();
  if (accessToken) headers.Authorization = "Bearer " + accessToken;
  const response = await fetch(path, Object.assign({}, options, { headers: headers }));
  let data = {};
  const raw = await response.text();
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch (_error) {
      data = {};
    }
  }
  if (response.status === 401 && path.indexOf("/auth/") !== 0) {
    // Ne pas tuer une session plus récente : une 401 en retard (requête d'avant login) doit être ignorée.
    if (accessToken && accessToken === token()) {
      expireSession("Session expirée. Veuillez vous reconnecter.");
    }
    throw new Error("Session expirée. Veuillez vous reconnecter.");
  }
  if (!response.ok) throw new Error(apiMessage(data, response.status));
  return data;
}

export async function invoke(action, input) {
  return api("/v1/agentforce/invoke", {
    method: "POST",
    body: JSON.stringify({ action: action, input: input || {} }),
  });
}
