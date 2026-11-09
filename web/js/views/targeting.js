import { invoke } from "../api.js";
import { fail, mountTemplate, setOut, statusBadge, wait } from "../ui.js";

export function render(root) {
  mountTemplate("view-targeting", root);
  document.getElementById("btn-run").addEventListener("click", async function () {
    const button = this;
    button.disabled = true;
    wait("out-run", "Ciblage du modèle, puis deux briefs (sûr et dangereux)…");
    try {
      const report = await invoke("run_targeted_campaign", {});
      const t = report.target || {};
      const rec = (report.campaigns || {}).recommended || {};
      const blocked = (report.campaigns || {}).blocked || {};
      const mix = Object.keys(t.mix || {}).map((name) => name + " " + t.mix[name]).join(", ");
      const parts = [
        "Clients non vus : " + t.audience +
          "    retenus p ≥ " + Number(t.threshold).toFixed(2) + " : " + t.selected_count +
          "    réponses : " + t.hits + " (" + (Number(t.rate) * 100).toFixed(1) + " %)\n",
        "Composition : " + mix + "\n",
        "Segment dominant : " + (t.dominant_segment || "") + "\n",
      ];
      if (t.note) parts.push(t.note + "\n");
      parts.push("\n", "Campagne recommandée  " + (rec.campaign_id || "") + "  ", statusBadge(rec.status),
        "    envois " + (rec.status === "blocked" ? 0 : t.selected_count) + "\n");
      parts.push("Campagne dangereuse  " + (blocked.campaign_id || "") + "  ", statusBadge(blocked.status),
        "    envois 0\n");
      parts.push("\nLe modèle réduit l’audience ; un brief refusé part à zéro.");
      setOut("out-run", parts);
    } catch (error) {
      fail("out-run", error);
    } finally {
      button.disabled = false;
    }
  });
}
