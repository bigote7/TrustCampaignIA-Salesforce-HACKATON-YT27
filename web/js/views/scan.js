import { invoke } from "../api.js";
import { bindFillButtons, fail, findings, mountTemplate, setOut, statusBadge, wait } from "../ui.js";

export function render(root) {
  mountTemplate("view-scan", root);
  bindFillButtons(root);
  document.getElementById("btn-scan").addEventListener("click", async function () {
    const text = document.getElementById("scan-text").value.trim();
    if (!text) return fail("out-scan", "Saisissez un texte.");
    const button = this;
    button.disabled = true;
    wait("out-scan", "Contrôle en cours…");
    try {
      const report = await invoke("scan_content", { text: text });
      const status = report.decision === "allow" ? "approved" : report.decision === "review" ? "needs_review" : "blocked";
      setOut("out-scan", [
        statusBadge(status),
        "  risque " + report.risk_score + "/100\n" + findings(report.findings),
      ]);
    } catch (error) {
      fail("out-scan", error);
    } finally {
      button.disabled = false;
    }
  });
}
