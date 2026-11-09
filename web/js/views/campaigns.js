import { invoke } from "../api.js";
import { fail, findings, mountTemplate, setOut, statusBadge, wait } from "../ui.js";

export function render(root) {
  mountTemplate("view-campaigns", root);
  document.getElementById("link-campaign-new").addEventListener("click", (event) => {
    event.preventDefault();
    location.hash = "#/campaigns/new";
  });
  document.getElementById("btn-gen").addEventListener("click", async function () {
    const brief = document.getElementById("gen-brief").value.trim();
    const segment = document.getElementById("gen-segment").value;
    const channel = document.getElementById("gen-channel").value;
    if (!brief) return fail("out-gen", "Le brief est obligatoire.");
    const button = this;
    button.disabled = true;
    wait("out-gen", "Rédaction et filtre…");
    try {
      const result = await invoke("generate_campaign", { brief: brief, segment: segment, channel: channel });
      const audience = result.audience || {};
      const parts = [
        statusBadge(result.status),
        "  " + (result.campaign_id || "") + "  risque " + result.risk_score + "/100\n",
        "Audience : " + (audience.eligible || 0) + " éligibles / " + (audience.total || 0) +
          " (" + (audience.source || "") + ")\n",
        findings(result.findings),
      ];
      if (result.status !== "blocked") {
        parts.push("\n\nObjet : " + (result.subject || "") + "\n" + (result.body || ""));
      } else {
        parts.push("\n\nMessage non produit pour envoi.");
      }
      setOut("out-gen", parts);
    } catch (error) {
      fail("out-gen", error);
    } finally {
      button.disabled = false;
    }
  });
}
