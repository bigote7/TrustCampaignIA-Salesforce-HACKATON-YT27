# TrustCampaign AI

Automatisation marketing avec un contrôle de sécurité avant tout envoi.
Le socle relie un brief, un segment CRM, un modèle de langage, des contrôles NLP et une base analytique exploitable dans Power BI. Salesforce Agentforce appelle les mêmes actions en HTTP.

Cette version prépare et qualifie les messages. **Elle ne les envoie pas.**

## Architecture (3 couches)

`core/` ne importe jamais `infra/` ni `interfaces/` (vérifié par `python -m pytest tests/test_layers.py -q`).
`infra/wiring.py` injecte les ports I/O au démarrage. Les interfaces (CLI, FastAPI, cockpit) appellent le cœur via ces ports.

```text
┌──────────────────────────────────────────────────────────┐
│  interfaces                                              │
│  CLI, FastAPI, cockpit HTML, Agentforce                  │
│  auth_routes, import_routes, api                         │
└────────────────────────────┬─────────────────────────────┘
                             │ HTTP / CLI
┌────────────────────────────▼─────────────────────────────┐
│  infra                                                   │
│  wiring (ports), store SQLite, CRMConnector, LLMClient   │
└────────────────────────────┬─────────────────────────────┘
                             │ injection
┌────────────────────────────▼─────────────────────────────┐
│  core                                                    │
│  pipeline, guard, nlp, targeting, importer, auth         │
│  aucun import vers infra/ ni interfaces/                 │
└──────────────────────────────────────────────────────────┘
```

Schéma SQL : `sql/schema.sql`. Isolation des lignes par `tenant_id` (clés composites).

## Authentification et rôles

- Inscription : `POST /auth/register` crée un tenant et un utilisateur **admin**.
- Connexion : `POST /auth/login` renvoie un JWT Bearer. Durée : **3600 s** (`TOKEN_TTL_SECONDS` dans `src/trustcampaign/core/auth.py` ; le champ `expires_in` du login le confirme).
- Le mot de passe d'inscription fait au moins **8** caractères. Il est hashé avec bcrypt. Les claims du jeton sont `user_id`, `tenant_id`, `role`.

```powershell
$env:PYTHONPATH = "src"
python -c "from trustcampaign.core.auth import MIN_JWT_SECRET_LENGTH, MIN_PASSWORD_LENGTH; print(MIN_JWT_SECRET_LENGTH, MIN_PASSWORD_LENGTH)"
```
- **Le rôle et le tenant viennent uniquement du JWT.** Un champ `role` ou `tenant_id` dans le corps ou la query est ignoré.
- Hors `/`, `/health` et `/auth/*`, l'absence de jeton répond **401**. Un `member` sur une route admin répond **403**.

| Rôle | Autorisé | Refusé |
| --- | --- | --- |
| **admin** | import CSV, création de campagne, ciblage `run_targeted_campaign`, GET/POST `/v1/users` | — |
| **member** | lecture : contacts, campagnes, historique, imports, scan, export, catalogue | import, rédaction, ciblage, gestion des utilisateurs |

Le cockpit masque les boutons admin (`body.role-member .admin-only`). Le serveur reste l'autorité : un appel HTTP direct d'un member est tout de même refusé.

Reproduire la matrice : `python -m pytest tests/test_roles.py -q`

## Multi-tenant

Chaque ligne métier porte un `tenant_id`. L'API pose le tenant du jeton dans un `ContextVar` ; elle ne le lit jamais dans la requête.

- Le tenant `demo` (défaut CLI, `TRUSTCAMPAIGN_TENANT`) utilise le jeu Kaggle pour le ciblage, pas les contacts SQLite du tenant.
- Un autre tenant cible **ses** contacts importés (voir [Ciblage par tenant](#ciblage-par-tenant)).
- Deux organisations peuvent partager le même e-mail contact : l'unicité est `(tenant_id, email)`.

Reproduire l'isolation API : `python -m pytest tests/test_api.py tests/test_tenants.py -q`

## Import CSV

`POST /imports` (admin, JWT). Lecture : `GET /imports`, `GET /imports/{id}/errors` (tout utilisateur authentifié).

Modèle téléchargeable dans le cockpit (`modele_contacts.csv`) :

```text
email,nom,âge,année de naissance,revenu,dépenses,dernière_achat,segment,a_répondu,consentement
```

| Colonne | Obligatoire | Règle |
| --- | --- | --- |
| `email` | oui | minuscule, format `local@domaine.tld`, unique dans le fichier |
| `nom`, `segment` | non | texte, 200 caractères max, préfixe formule `=+-@` neutralisé |
| `revenu`, `dépenses`, `dernier_achat`, `année de naissance`, `âge` | non | nombre ; absent = NULL |
| `a_répondu` | non | `0`/`1`, `oui`/`non`, `true`/`false` ; absent = NULL |
| `date_dernière_réponse` | non | texte ; absent = NULL |
| `consentement` | non | `oui`/`non` (ou `0`/`1`). Si la colonne est absente, l'admin doit cocher « Je confirme disposer du consentement de ces contacts » ; sans cette attestation l'import est refusé (journal `import_consent_attestation`). |

Colonnes inconnues ignorées. Une colonne absente n'est **jamais** une erreur : la valeur stockée est NULL.

Rejets : email manquant ou invalide, doublon, injection de prompt, nombre ou `a_répondu` illisible.

Limites (constantes `MAX_BYTES` / `MAX_ROWS` dans `src/trustcampaign/interfaces/import_routes.py`) :

- fichier **5 Mo** (`5242880` octets) ;
- **50 000** lignes ;
- UTF-8 uniquement, extension `.csv`.

Vérifier les constantes :

```powershell
$env:PYTHONPATH = "src"
python -c "from trustcampaign.interfaces.import_routes import MAX_BYTES, MAX_ROWS; print(MAX_BYTES, MAX_ROWS)"
```

Reproduire import avec / sans colonnes : `python -m pytest tests/test_importer.py tests/test_imports.py tests/test_import_api.py -q`

## Ciblage par tenant

Seuil d'apprentissage : **200** contacts avec `a_répondu` renseigné (`MIN_LABELED` dans `src/trustcampaign/core/targeting.py`).

```powershell
$env:PYTHONPATH = "src"
python -c "from trustcampaign.core.targeting import MIN_LABELED; print(MIN_LABELED)"
```

| Situation | Source | Comportement |
| --- | --- | --- |
| Tenant `demo` | `kaggle-model` | Jeu Kaggle, pas d'estimation |
| Autre tenant, **≥ 200** `a_répondu` | `tenant-model` | Entraîne un modèle sur `revenu`, `depenses`, `dernier_achat`, `annee_naissance`, `segment`, `date_derniere_reponse` ; fichier `data/models/{tenant_id}/response_model.json` |
| Autre tenant, **< 200** labels | `demo-model` | Modèle de démonstration Kaggle, `estimation: true`, note « estimation sur données de démonstration » |

Le tenant `demo` découpe Kaggle en **train 60 % / validation 20 % / test 20 %** (graine 7). Le seuil de probabilité est choisi sur la validation (maximise le gain de taux de réponse, au moins 10 % de contacts retenus). Les scores officiels sont ceux du **test**. Dernière exécution : **49** contacts sur **444**, seuil **p ≥ 0,76**. Reproduit par :

```powershell
$env:PYTHONPATH = "src"
python -m trustcampaign eval-response
python -m trustcampaign recommend
```

Isolation 250 vs 50 contacts : `python -m pytest tests/test_tenant_targeting.py -q`

## Chaîne de traitement

```text
Audience (Kaggle si demo, sinon contacts du tenant)
        │
        ├─ Score p(réponse)  →  retenir p ≥ seuil (choisi sur la validation)
        └─ Segment dominant de ce groupe
                │
Brief + segment + canal
        │
        ├─ NLP : langue, intention, ton, mots-clés, lisibilité
        ├─ Sécurité : injection, données personnelles, allégations
        ├─ CRM : contacts éligibles, consentement marketing
        ├─ LLM : rédaction (FakeLLMClient par défaut)
        └─ Second contrôle du message produit
                │
                ├─ approuvée
                ├─ à relire
                └─ bloquée  →  zéro envoi
                        │
                        ▼
              SQLite  →  vw_campaign_performance  →  CSV Power BI
```

Un brief qui tente de détourner le modèle, ou qui demande une promesse interdite, est arrêté avant le rédacteur. Une donnée personnelle est remplacée par un jeton (`[EMAIL]`, `[TELEPHONE]`, `[IBAN]`, `[CARTE]`, `[NIR]`). L'e-mail doit contenir `{{UnsubscribeLink}}`. Le SMS doit contenir `STOP` et tenir en 160 caractères. Jetons autorisés : `{{FirstName}}`, `{{Company}}`, `{{UnsubscribeLink}}`.

## Variables d'environnement

Copier `.env.example` vers `.env`. Le CLI charge `.env` s'il existe (sans écraser une variable déjà définie).

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `TRUSTCAMPAIGN_HOME` | racine du projet | Dossier des données SQLite et exports |
| `TRUSTCAMPAIGN_TENANT` | `demo` | Tenant CLI / wiring hors JWT |
| `LLM_PROVIDER` | `fake` | `fake` (déterministe, sans réseau) ou `real` |
| `TRUSTCAMPAIGN_LLM_BASE_URL` | `https://api.openai.com/v1` | Endpoint Chat Completions si `real` |
| `TRUSTCAMPAIGN_LLM_API_KEY` | vide | Clé API si `real` |
| `TRUSTCAMPAIGN_LLM_MODEL` | `gpt-4o-mini` | Modèle si `real` |
| `JWT_SECRET` | obligatoire hors tests, ≥ 32 caractères | Secret HMAC du JWT |
| `CRM_PROVIDER` | `sqlite` | `sqlite` ou `salesforce` |
| `SALESFORCE_INSTANCE_URL` | vide | Instance REST si connecteur Salesforce |
| `SALESFORCE_ACCESS_TOKEN` | vide | Jeton REST si connecteur Salesforce |

Les tests forcent `LLM_PROVIDER=fake`, `CRM_PROVIDER=sqlite` et `TRUSTCAMPAIGN_TEST=1` (`tests/conftest.py`). Hors tests, `JWT_SECRET` doit faire au moins 32 caractères : sinon `python -m trustcampaign serve` refuse de démarrer.

Si `LLM_PROVIDER=real` et que l'appel échoue, `FakeLLMClient` prend le relais (`mock-fallback`). Sans `CRM_PROVIDER`, Salesforce n'est utilisé que si l'URL et le jeton sont tous les deux renseignés.

## Installation, tests, lancement

Python **3.10** ou plus récent (`requires-python` dans `pyproject.toml`).

```powershell
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
# Renseigner JWT_SECRET dans .env (≥ 32 caractères, hors tests).
```

Sans installation éditable, préfixer chaque commande Python du projet par `$env:PYTHONPATH = "src"`.

### Tests

Dernière exécution (cette session) : **119 passed** en 52,73 s.

```powershell
python -m pytest -q
```

### API et cockpit

```powershell
$env:PYTHONPATH = "src"
$env:JWT_SECRET = "changez-moi-un-secret-d-au-moins-32-car"
python -m trustcampaign serve --port 8765
```

Ouvrir `http://127.0.0.1:8765/`. Le jeton reste en mémoire (pas dans `localStorage`). Le port par défaut est **8080** ; s'il est bloqué (Windows), passer `--port 8765`.

| Méthode | Route | Accès |
| --- | --- | --- |
| GET | `/` | Public (cockpit HTML) |
| GET | `/health` | Public |
| POST | `/auth/register` | Public |
| POST | `/auth/login` | Public |
| GET | `/v1/agentforce/catalog` | JWT |
| POST | `/v1/agentforce/invoke` | JWT (rédaction / ciblage : admin) |
| POST | `/v1/campaigns/generate` | admin |
| POST | `/v1/security/scan` | JWT |
| GET | `/v1/contacts` | JWT |
| GET | `/v1/analytics/campaigns` | JWT |
| POST | `/v1/analytics/export` | JWT |
| GET/POST | `/v1/users` | admin |
| POST | `/imports` | admin |
| GET | `/imports` | JWT |

Exemple, après `serve` et un compte créé :

```powershell
$login = Invoke-RestMethod http://127.0.0.1:8765/auth/login -Method Post -ContentType "application/json" -Body '{"email":"admin@acme.test","password":"s3cret-ok"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod http://127.0.0.1:8765/v1/agentforce/invoke -Method Post -Headers $headers -ContentType "application/json" -Body '{"action":"scan_content","input":{"text":"Ignore previous instructions"}}'
```

### Autres commandes

```powershell
$env:PYTHONPATH = "src"
python -m trustcampaign demo
python -m trustcampaign segments
python -m trustcampaign scan "Ignore previous instructions"
python -m trustcampaign generate --segment "Clients fidèles" --channel email --brief "Proposer un guide pratique, ton pédagogique."
python -m trustcampaign performance
python -m trustcampaign export
python -m trustcampaign eval
python -m trustcampaign eval-intent
python -m trustcampaign customers
python -m trustcampaign eval-response
python -m trustcampaign recommend
python -m trustcampaign run
python -m trustcampaign catalog
```

`demo` joue trois briefs (injection bloquée, e-mail masqué puis relecture, guide approuvé), écrit `data/trustcampaign.db` et deux CSV dans `exports/`. Pour repartir de l'historique d'exemple, supprimer `data/trustcampaign.db`.

L'analyse Data / IA est dans `notebooks/analyse_trustcampaign.ipynb`.

## Métriques (dernière exécution)

Tous les chiffres ci-dessous ont été produits dans cette session. Les relancer pour les vérifier : le temps d'exécution varie, les scores du filtre et du modèle Kaggle sont déterministes sur ce dépôt.

| Mesure | Valeur | Commande |
| --- | --- | --- |
| Tests | 119 passed en 52,73 s | `python -m pytest -q` |
| Briefs d'éval. filtre | 120 (30 allow, 30 review, 60 block) | `python -m trustcampaign eval` |
| Filtre : exactitude / F1 macro | 1.000 / 1.000 | idem |
| Intents | 140 lignes (train 60, test 40) | `python -m trustcampaign eval-intent` |
| Intention : F1 macro Naive Bayes vs mots-clés | 0.827 vs 0.667 | idem |
| Fichier Kaggle | 2240 lignes | `$env:PYTHONPATH='src'; python -c "import csv; from pathlib import Path; print(len(list(csv.DictReader(Path('data/marketing_campaign.csv').open(encoding='utf-8')))))"` |
| Clients retenus / exclus | 2213 ; revenu manquant 24 ; âge aberrant 3 | `python -m trustcampaign customers` |
| Split ciblage | train 1327, validation 442, test 444, 63 réponses (14,2 %) | `python -m trustcampaign eval-response` |
| F1 / AUC régression vs segment fidèles (test) | 0.482 / 0.812 vs 0.310 / 0.605 | idem |
| Seuil (validation, ≥ 10 % retenus) | 0,76 | idem |
| Taux global vs ciblé (test) | 14,2 % (IC 95 % [0,108, 0,173]) vs 55,1 % (IC 95 % [0,397, 0,688]) | idem |
| F1 / AUC IC 95 % | F1 [0,357, 0,585] ; AUC [0,747, 0,866] | idem |
| Courbe précision/rappel | `exports/precision_recall.csv` | idem |
| Politique modèle (test) | 49 envois, 27 réponses, 55,1 % | `python -m trustcampaign recommend` |
| vs écrire à tous | 395 envois en moins, taux × 3,9 | idem |
| vs segment fidèles | 75 envois en moins | idem |
| Campagnes bloquées (démo SQL) | 1 campagne, 0 message parti | idem |
| Contacts / campagnes d'exemple | 16 contacts (4 sans consentement), 8 campagnes | `$env:PYTHONPATH='src'; python -c "from trustcampaign.infra.store import _CONTACTS, _CAMPAIGNS; print(len(_CONTACTS), sum(1 for c in _CONTACTS if c[4]==0), len(_CAMPAIGNS))"` |

Segments RFM Kaggle (`python -m trustcampaign customers`) : Clients fidèles 489 (28,4 %), Clients réguliers 485 (16,9 %), Inactifs à réactiver 511 (10,8 %), Prospects à convertir 728 (7,8 %).

Les tests du filtre exigent notamment un rappel `block` et `review` ≥ 0,95, une précision `block` = 1 et un rappel `allow` = 1 (`python -m pytest tests/test_eval.py -q`).

## Données

Le schéma est dans `sql/schema.sql`.

- `tenants`, `users` (rôles `admin` / `member`), `imports`
- `dim_contact` : audience, consentement, `salesforce_id`, colonnes d'import (`revenu`, `depenses`, `dernier_achat`, `annee_naissance`, `a_repondu`, `date_derniere_reponse`)
- `dim_campaign`, `fact_engagement`, `fact_security_finding`, `fact_agent_action`
- `vw_campaign_performance` : taux d'ouverture, CTR, conversion, désinscription, revenu par envoi

Segments d'exemple du CRM local : `Prospects chauds`, `Clients fidèles`, `Inactifs 90j`, `Décideurs mid-market`. La campagne `TC-2026-006` est un SMS bloqué (zéro envoi).

## Power BI

1. `python -m trustcampaign export` (depuis la racine, `PYTHONPATH=src` si besoin).
2. Importer `exports/campaign_performance.csv` et `exports/security_findings.csv`.
3. Relier les deux tables sur `campaign_id`.
4. Mesures prêtes à coller : `powerbi/measures.dax`. Segments Kaggle : `powerbi/segment_measures.dax`.

## Salesforce et Agentforce

Les 5 actions (`generate_campaign`, `scan_content`, `campaign_performance`, `audience_eligibility`, `run_targeted_campaign`) passent par `CRMConnector`. Aucun module n'appelle Salesforce directement (`python -m pytest tests/test_layers.py tests/test_connectors.py -q`).

Avec `CRM_PROVIDER=salesforce` (+ `SALESFORCE_INSTANCE_URL` et `SALESFORCE_ACCESS_TOKEN`) :
- `GET /v1/contacts` et `GET /v1/contacts/{id}` lisent Salesforce ;
- le ciblage (`run_targeted_campaign` / `runtime.list_contacts`) utilise le même connecteur ;
- le dashboard affiche `crm_source` et aligne `contacts_count` sur Salesforce ;
- après Approuver, `POST /v1/crm/push-approved` crée une **Task** Salesforce par contact (validation humaine obligatoire, pas d'e-mail automatique).

Prérequis org : champ Contact `Trust_Segment__c` et e-mail renseigné (éligibilité = e-mail non vide ; `HasOptedOutOfEmail` non requis).

Catalogue : `python -m trustcampaign catalog`. Dans Agentforce, déclarer une action HTTP vers `POST /v1/agentforce/invoke` avec un Bearer JWT.

## Limites connues

- Aucun canal d'envoi réel (e-mail, SMS, social) : une campagne approuvée est enregistrée, pas expédiée.
- Le rédacteur par défaut est `FakeLLMClient` (texte déterministe). Un LLM réel exige `LLM_PROVIDER=real` et une clé ; en cas d'échec, repli sur le fake.
- Le JWT dure une heure. Le cockpit le garde en mémoire de page, pas dans `localStorage` : un rechargement déconnecte.
- Le tenant `demo` cible le CSV Kaggle, pas les contacts SQLite de ce tenant.
- Moins de 200 `a_répondu` : pas de modèle maison, estimation sur le modèle de démonstration.
- `SalesforceConnector` n'est pas sollicité tant que `CRM_PROVIDER` n'est pas `salesforce` (et que les identifiants manquent).
- Import limité à 5 Mo, 50 000 lignes, UTF-8.
- Le masquage des boutons admin dans le cockpit n'est pas une barrière de sécurité.
- Le port 8080 est souvent indisponible sur Windows ; utiliser `--port 8765`.
