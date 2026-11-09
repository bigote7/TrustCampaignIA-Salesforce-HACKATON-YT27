import { api } from "../api.js";
import { emptyState, fail, mountTemplate, openModal, renderTable, skeleton, setText } from "../ui.js";

export function render(root) {
  mountTemplate("view-contacts", root);
  document.getElementById("btn-contacts").addEventListener("click", loadContacts);
  loadContacts();
}

async function loadContacts() {
  const node = document.getElementById("out-contacts");
  node.className = "out";
  node.replaceChildren(skeleton(5));
  try {
    const data = await api("/v1/contacts");
    const rows = data.contacts || [];
    if (!rows.length) {
      node.className = "out";
      node.replaceChildren(emptyState("Aucun contact.", "Importez un CSV ou attendez un sync CRM."));
      return;
    }
    renderTable(
      "out-contacts",
      ["Nom", "E-mail", "Segment", "A répondu", "Consentement"],
      rows.map((item) => [
        item.full_name,
        item.email,
        item.segment,
        item.a_repondu ?? item.response ?? "—",
        item.marketing_consent ? "oui" : "non",
      ]),
      (index) => showContact(rows[index])
    );
  } catch (error) {
    fail("out-contacts", error);
  }
}

async function showContact(row) {
  try {
    const detail = await api("/v1/contacts/" + encodeURIComponent(row.contact_id));
    const list = document.createElement("dl");
    [
      ["Identifiant", detail.contact_id],
      ["Nom", detail.full_name],
      ["E-mail", detail.email],
      ["Segment", detail.segment],
      ["A répondu", detail.a_repondu ?? detail.response],
      ["Revenu", detail.revenu ?? detail.income],
      ["Dépenses", detail.depenses ?? detail.spend],
    ].forEach(([label, value]) => {
      const dt = document.createElement("dt");
      dt.textContent = label;
      const dd = document.createElement("dd");
      dd.textContent = value == null || value === "" ? "—" : String(value);
      list.append(dt, dd);
    });
    openModal({ title: detail.full_name || "Contact", body: list });
  } catch (error) {
    setText("out-contacts", error.message || String(error), "error");
  }
}
