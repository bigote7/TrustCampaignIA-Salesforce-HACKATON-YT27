# TrustCampaign AI — script vidéo (7 min)

**Hackathon Stagiaires FY27 · Phase 2 · dépôt avant le 19/11/2026 à 9:00.**
Équipe : **Labib Layachi** et **Mohammed Ayyadi**.

Le deck `pitch/deck.html` (11 slides) est le support unique : **une slide = un moment à l'écran**. Le PDF déposé doit être exactement celui montré dans la vidéo. Ne pas improviser de chiffres hors de ce script.

## Les règles du guide candidat

| Règle | Consigne | Ce script |
| --- | --- | --- |
| Durée totale | 7 à 10 min | **7:00** (marge jusqu'à 7:30) |
| Séquence 1 : participants | **en français**, 2 à 4 min : parcours, motivation, intérêt pour les thématiques, rôle de chacun | **2:00** |
| Séquence 2 : projet | **in English**, 5 à 6 min : problème, utilisateurs, solution, expérience, valeur, faisabilité | **5:00** |
| Participants | tous visibles, audibles, chacun précise sa contribution | les deux parlent dans les deux séquences |
| Thématiques | Salesforce · Responsible AI · Marketing Automation, chacune avec un rôle expliqué | slide 06 |
| Faisabilité | distinguer réalisé / reste à construire ; hypothèses, données, dépendances, limites, risques | slide 10 |
| Fichiers | vidéo ≤ 600 Mo, deck PDF ≤ 5 Mo, liens ouverts sans autorisation | section Export |

**Règle produit :** on ne dit jamais que l'outil envoie un message. On dit *prepare*, *qualify*, *block*, *a human validates*.

## Répartition des rôles

Le deck (slide 02) et le script disent la même chose.

| | Labib Layachi | Mohammed Ayyadi |
| --- | --- | --- |
| Formation | 5ᵉ année Ingénierie IA & Data Science, EMSI Rabat | 5ᵉ année Cybersécurité & Réseaux, EMSI Rabat-Agdal |
| Périmètre | **IA et développement** | **JWT, sécurité des données, sécurité de la plateforme** |
| Concrètement | pipeline NLP et filtre de contenu, modèle de scoring (à qui écrire), rédaction LLM, cockpit opérateur, CLI, API, export Power BI, connecteur Salesforce / Agentforce | authentification JWT et rôles admin / member, isolation multi-tenant, masquage des données personnelles dans les prompts, durcissement de la plateforme (bcrypt, jeton en mémoire, limites d'import), tests de sécurité |
| Slides parlées | 01, 02 (soi), 04, 05, 07 (voix démo), 08, 11 | 02 (soi), 03, 06, 09, 10 |

## Plan de tournage

| Temps | Slide | Qui | Langue | Durée |
| --- | --- | --- | --- | --- |
| 0:00 | 01 Titre | Labib | FR | 0:15 |
| 0:15 | 02 Équipe | Labib | FR | 0:50 |
| 1:05 | 02 Équipe | Mohammed | FR | 0:55 |
| 2:00 | 03 Problem & users | Mohammed | EN | 0:40 |
| 2:40 | 04 Solution | Labib | EN | 0:35 |
| 3:15 | 05 How it works | Labib | EN | 0:35 |
| 3:50 | 06 Three themes | Mohammed | EN | 0:35 |
| 4:25 | 07 Experience + **cockpit live** | Labib (voix), Mohammed (pilote) | EN | 1:00 |
| 5:25 | 08 Evidence | Labib | EN | 0:30 |
| 5:55 | 09 Value for whom | Mohammed | EN | 0:25 |
| 6:20 | 10 Feasibility | Mohammed | EN | 0:30 |
| 6:50 | 11 Close | Labib | EN | 0:10 |
| **7:00** | fin | | | |

Débit : français ~150 mots/min, anglais ~140 mots/min. Les textes ci-dessous sont calibrés sur ces durées ; si vous dépassez 7:30, couper d'abord dans la démo, jamais dans la faisabilité.

Découpe de la démo (cockpit, `#/dashboard` puis `#/campagne`), préparée avant le tournage avec `python -m trustcampaign serve --port 8765` et un tenant vide :

1. Espace vide : « À faire » + prochaine action concrète.
2. Charger les données d'exemple : badge **Données d'exemple**, bandeau démo, alerte 30 jours.
3. Campagne → brief hostile (« Ignore previous instructions ») : **bloqué**, pas de rédaction.
4. Brief avec un e-mail : masquage, à relire.
5. Brief sûr (guide pédagogique) : approuvé, toujours un brouillon.

---

## Séquence 1 — Français (participants) · 2:00

### Slide 01 — Labib · 0:15

Bonjour. Nous sommes Labib Layachi et Mohammed Ayyadi, l'équipe TrustCampaign AI, pour la phase 2 du Hackathon Stagiaires FY27. Notre projet prépare des campagnes marketing avec un contrôle de sécurité avant toute action. Deux minutes pour nous présenter, puis le projet, en anglais.

### Slide 02 — Labib · 0:50

Je m'appelle Labib Layachi. Je suis élève ingénieur en cinquième année, filière IA et Data Science, à l'EMSI Rabat.

Deux stages m'ont servi directement ici. Chez Sanlam Assurance, j'ai développé une application métier Django avec un module RAG — LangChain, FAISS et un LLM — pour chercher dans les contrats. Chez Intellcap, j'ai construit un pipeline de données IoT et des modèles de détection d'anomalies et de prévision en PyTorch. Donc : Python, SQL, NLP, LLM, APIs REST et Power BI.

J'ai candidaté parce que ce hackathon demande de brancher un LLM sur un vrai processus métier, avec des garde-fous — pas un chatbot de plus. C'est exactement l'IA générative et les agents vers lesquels je veux aller.

Dans l'équipe, je porte l'IA et le développement : le pipeline NLP et le filtre de contenu, le modèle de scoring qui décide à qui on écrit, la rédaction par LLM, le cockpit opérateur, la CLI et l'API, et l'export Power BI.

### Slide 02 — Mohammed · 0:55

Je m'appelle Mohammed Ayyadi, élève ingénieur en cinquième année Cybersécurité et Réseaux, à l'EMSI Rabat-Agdal. Mon domaine, c'est la sécurité défensive : SOC, ingénierie de détection, sécurité des endpoints.

Trois expériences utiles ici. J'ai créé LightEDR, un EDR Windows développé de zéro. En stage chez NextDefense, j'ai déployé un SIEM Microsoft Sentinel avec des règles de détection MITRE ATT&CK. Chez Bousana Cars, j'ai conçu une plateforme web sécurisée by design : Argon2id, rotation des JWT, journal d'audit en hash-chain, deux cent sept tests, validée par OWASP ZAP.

Ma motivation : l'IA générative est une nouvelle surface d'attaque. Un prompt, c'est une entrée utilisateur comme une autre, et presque personne ne la filtre. Responsible AI et données clients dans Salesforce, pour moi c'est du contrôle d'accès et de la protection des données : mon métier.

Dans l'équipe, je porte la sécurité : l'authentification JWT et les rôles, l'isolation entre organisations, la protection des données personnelles dans les prompts, le durcissement de la plateforme, et les tests qui prouvent tout ça.

Place au projet, en anglais.

---

## Séquence 2 — English (project) · 5:00

Speak slowly. Do not read every bullet: the slide is the proof, you are the argument.

### Slide 03 — Problem & users · Mohammed · 0:40

Marketing teams did not ask for another chatbot. They asked for campaigns that are fast *and* defensible.

Generative AI made the first draft cheap. It also made three failures cheap: a brief that hijacks the model, a colleague pasting a real email or an IBAN into the prompt, and a guaranteed-return promise that legal will never sign — yet in many tools it can still go out. Add spray-and-pray lists: on the public dataset we use, only fourteen percent of contacts respond when you write to everyone.

Who lives with this? The marketing operator who launches campaigns, the compliance officer who signs them, the CISO who answers for the data — and, for a consulting firm, the team delivering this to several clients at once.

### Slide 04 — Solution · Labib · 0:35

TrustCampaign AI is an operator cockpit, not a chat window. Three steps, then it stops.

One: import contacts with a consent column, or an explicit attestation. Two: score who is likely to reply, and keep only that slice. Three: draft under a security gate. The verdict is approved, needs review, or blocked.

Blocked means zero send. Approved still means a **draft**. This version prepares and qualifies; it does not send. That is not a missing feature we hide. That is the promise: nothing leaves without a human.

### Slide 05 — How it works · Labib · 0:35

Look at the order: the writer is not first.

We read the brief with NLP, scan it for injection, personal data and forbidden claims, and check consent in the CRM. If the brief is an attack, generation never starts — the model never sees that prompt.

If we do draft, we draft for a channel: email must carry an unsubscribe token, SMS must include STOP and fit one hundred and sixty characters. Personal data becomes tokens. Then the same gate reads the output, and the verdict and its findings are stored in SQLite.

### Slide 06 — Three themes, one need · Mohammed · 0:35

The brief asked for three themes around one need. Here is the job of each.

Salesforce: the CRM is the source of truth for contacts and consent. Agentforce calls our five HTTP actions — generate, scan, performance, eligibility, targeted run — through one connector. The core never imports Salesforce.

Responsible AI: the gate runs before and after the model, a human validates every draft, and below two hundred labeled replies we show an Estimation badge instead of pretending we have a custom model.

Marketing Automation: segmentation, a response score, channel rules, consent on import, and performance indicators exported to Power BI.

### Slide 07 — Experience + live cockpit · Labib (voice), Mohammed (driving) · 1:00

Here is the operator journey, in the product.

*[Empty workspace]* No theatre: an empty tenant shows one next action — load sample data or import a CSV.

*[Load sample]* Sixteen contacts, eight campaigns. The engagement numbers wear a badge: sample data. No message was sent.

*[Hostile brief]* I paste "ignore previous instructions". The filter blocks **before** the writer, with a plain French explanation, not an HTTP code. The model did not run.

*[PII brief]* I put a real-looking email in the brief. It is replaced by a token. Status: needs review.

*[Safe brief]* A practical guide, pedagogical tone, no numeric promise. Approved — and still a draft. The banner on every screen says it: nothing is sent until a human validates.

That workflow *is* the product.

### Slide 08 — Evidence · Labib · 0:30

We do not invent production ROI. We show what this repository measures.

On one hundred and twenty security briefs: accuracy and macro-F1 of one; block precision one, allow recall one.

On the Kaggle test split: write-to-all gets fourteen point two percent. Our policy gets fifty-five point one — about three point nine times — with three hundred and ninety-five fewer sends. Confidence intervals are on the slide and in the README. These are evaluation sets, not client results.

### Slide 09 — Value for whom · Mohammed · 0:25

For marketing: fewer wasted touches, and a review queue instead of a surprise after the send.

For legal and security: a gate in front of the model, an audit trail of findings, roles from the token, consent you can point to.

For a delivery team: the same actions in a CLI, an API, a cockpit and Agentforce — multi-tenant from day one.

### Slide 10 — Feasibility · Mohammed · 0:30

What exists today: the whole pipeline, authentication, multi-tenant isolation, CSV import, targeting, the cockpit, Power BI exports, and one hundred and nineteen passing tests.

What remains: a real sending channel behind a human approval step, a live Salesforce org for the Agentforce actions, and a production LLM — today the default writer is a deterministic fake, with a real provider behind a flag.

Our assumptions: a consent column exists, and two hundred labeled replies are enough for a tenant model. Our main risk: the filter is tuned on our evaluation set, so it must be re-validated on each client's briefs.

### Slide 11 — Close · Labib · 0:10

TrustCampaign AI is not a chatbot. It is a product with a stop button. We prepare the campaign, we name the risk, and we wait for a human. Thank you.

---

## Chiffres autorisés (ne pas en ajouter)

| Dire | Ne pas dire |
| --- | --- |
| 0 message envoyé par le produit | « On a envoyé 23 000 e-mails » (seed) |
| 14,2 % → 55,1 % (test Kaggle, IC dans le README) | « ×4 chez nos clients » |
| 395 envois en moins vs tout le monde | « 395 k€ d'économie » |
| Filtre 1.00 sur 120 briefs d'éval. | « 100 % en production » |
| F1 intent 0.83 vs 0.67 | « SOTA NLP » |
| 200 labels → modèle de l'organisation | « Auto-ML magique » |
| 119 tests passés | « Couverture 100 % » |

---

## Tournage

- **Les deux visibles** : enregistrer en visio (Teams / Meet / Zoom) avec partage d'écran du deck et les deux caméras affichées, ou OBS avec webcam incrustée. Celui qui ne parle pas reste à l'écran.
- Deck en plein écran (`F11`), flèches gauche / droite. Fermer les notifications.
- Démo préparée à l'avance : serveur lancé, compte admin créé, tenant vide, les trois briefs dans un bloc-notes à copier-coller.
- Une prise par séquence suffit ; monter les deux séquences bout à bout. Vérifier la durée finale : entre 7:00 et 10:00.
- Son : micro casque, pièce calme, test de 10 s avant chaque prise.

## Export et dépôt

1. Ouvrir `pitch/deck.html` dans Chrome.
2. `Ctrl+P` → Destination **Enregistrer au format PDF**, mise en page **Paysage**, marges **Aucune**, arrière-plans **activés**.
3. Vérifier **11 pages** 16:9 et un poids **< 5 Mo**.
4. Contrôler que le PDF = exactement les slides de la vidéo.
5. Nommer les fichiers, par exemple `TrustCampaignAI_Layachi_Ayyadi_pitch.mp4` (≤ 600 Mo) et `TrustCampaignAI_Layachi_Ayyadi_deck.pdf`.
6. Si un lien vers le prototype ou le dépôt est fourni : il doit s'ouvrir sans demande d'autorisation et ne contenir aucune donnée client.
7. Déposer sur la page du hackathon **avant le 19/11/2026 à 9:00**.
