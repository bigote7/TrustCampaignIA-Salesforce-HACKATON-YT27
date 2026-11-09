import { invoke } from "../api.js";
import { fail, mountTemplate, renderTable, setText, statusBadge, wait } from "../ui.js";

export function render(root) {
  mountTemplate("view-history", root);
  document.getElementById("btn-hist").addEventListener("click", loadHistory);
  loadHistory();
}

async function loadHistory() {
  wait("out-hist", "Lecture de l’historique…");
  try {
    const data = await invoke("campaign_performance", {});
    const rows = data.campaigns || [];
    if (!rows.length) {
      setText("out-hist", "Aucune campagne.");
      return;
    }
    renderTable(
      "out-hist",
      ["Campagne", "Statut", "Risque", "Envois", "Délivrés"],
      rows.slice(0, 12).map((row) => [
        row.campaign_name,
        { text: row.status, node: statusBadge(row.status) },
        row.risk_score,
        row.sends ?? "—",
        row.delivered ?? "—",
      ])
    );
  } catch (error) {
    fail("out-hist", error);
  }
}
