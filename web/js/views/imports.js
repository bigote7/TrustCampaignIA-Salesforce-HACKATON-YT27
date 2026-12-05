export const CSV_TEMPLATE = "email,nom,âge,année de naissance,revenu,dépenses,dernière_achat,segment,a_répondu,consentement\n" +
  "ada@example.com,Ada Lovelace,36,1815,45000,1200,12,Clients fidèles,oui,oui\n" +
  "bob@example.com,Bob Martin,42,1984,38000,800,30,Prospects à convertir,non,non\n";

export function render() {
  location.hash = "#/campagne/contacts";
}
