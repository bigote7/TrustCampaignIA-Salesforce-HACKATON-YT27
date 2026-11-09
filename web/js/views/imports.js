import { api } from "../api.js";
import { fail, mountTemplate, renderTable, setText, toast } from "../ui.js";

export const CSV_TEMPLATE = "email,nom,âge,année de naissance,revenu,dépenses,dernière_achat,segment,a_répondu\n" +
  "ada@example.com,Ada Lovelace,36,1815,45000,1200,12,Clients fidèles,oui\n" +
  "bob@example.com,Bob Martin,42,1984,38000,800,30,Prospects à convertir,non\n";

const IMPORT_STATUS = { pending: "en cours", done: "terminé", failed: "échoué" };

export function render(root) {
  mountTemplate("view-imports", root);
  document.getElementById("link-import-template").addEventListener("click", (event) => {
    event.preventDefault();
    const blob = new Blob([CSV_TEMPLATE], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "modele_contacts.csv";
    link.click();
    URL.revokeObjectURL(url);
  });
  document.getElementById("btn-import").addEventListener("click", async function () {
    const input = document.getElementById("import-file");
    const file = input.files && input.files[0];
    if (!file) return setText("out-import-summary", "Choisissez un fichier CSV.", "error");
    const button = this;
    button.disabled = true;
    setText("out-import-summary", "Import en cours…", "wait");
    setText("out-import-errors", "");
    try {
      const body = new FormData();
      body.append("file", file, file.name);
      const result = await api("/imports", { method: "POST", body: body });
      setText(
        "out-import-summary",
        "Lignes lues : " + result.rows_total +
          "  ·  valides : " + result.rows_ok +
          "  ·  rejetées : " + result.rows_rejected
      );
      toast("Import terminé.");
      await showImportErrors(result.import_id);
      await loadImportHistory();
    } catch (error) {
      setText("out-import-summary", error.message || String(error), "error");
      toast(error.message || String(error), "error");
    } finally {
      button.disabled = false;
    }
  });
  document.getElementById("btn-import-hist").addEventListener("click", loadImportHistory);
  loadImportHistory();
}

async function showImportErrors(importId) {
  const data = await api("/imports/" + encodeURIComponent(importId) + "/errors");
  const rejected = data.rejected || [];
  if (!rejected.length) {
    setText("out-import-errors", "Aucune ligne rejetée.");
    return;
  }
  renderTable(
    "out-import-errors",
    ["Ligne", "Raison"],
    rejected.map((item) => [item.ligne, item.raison])
  );
}

async function loadImportHistory() {
  setText("out-import-history", "Lecture des imports…", "wait");
  try {
    const data = await api("/imports");
    const rows = data.imports || [];
    if (!rows.length) {
      setText("out-import-history", "Aucun import pour ce tenant.");
      return;
    }
    renderTable(
      "out-import-history",
      ["Fichier", "Statut", "Valides", "Rejetées", "Date"],
      rows.map((item) => [
        item.filename,
        { text: IMPORT_STATUS[item.status] || item.status, node: badgeStatus(item.status) },
        item.rows_ok,
        item.rows_rejected,
        item.created_at,
      ]),
      (index) => {
        showImportErrors(rows[index].id).catch((error) => {
          setText("out-import-errors", error.message || String(error), "error");
        });
      }
    );
  } catch (error) {
    fail("out-import-history", error);
  }
}

function badgeStatus(status) {
  const span = document.createElement("span");
  span.className = "badge " + (status || "");
  span.textContent = IMPORT_STATUS[status] || status || "";
  return span;
}
