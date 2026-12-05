# -*- coding: utf-8 -*-
"""Dossier de pitch TrustCampaign AI — génération PDF. Usage unique."""
from fpdf import FPDF

OUT = r"C:\Users\HP\Desktop\5DATA\Agent_ marketing\pitch\TrustCampaignAI_Layachi_Ayyadi_dossier_pitch.pdf"
NAVY = (18, 38, 58)
ACCENT = (122, 95, 40)
INK = (28, 32, 36)
MUTED = (70, 82, 94)
CREAM = (244, 240, 234)
CARD = (255, 255, 255)
LINE = (207, 214, 221)


class Doc(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("Segoe", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, "TrustCampaign AI  ·  Dossier de pitch  ·  Phase 2  ·  Hackathon Stagiaires FY27", align="L")
        self.cell(0, 8, str(self.page_no()), align="R")


pdf = Doc(format="A4")
pdf.set_auto_page_break(auto=True, margin=18)
pdf.set_margins(18, 16, 18)
pdf.add_font("Segoe", "", r"C:\Windows\Fonts\segoeui.ttf")
pdf.add_font("Segoe", "B", r"C:\Windows\Fonts\segoeuib.ttf")
pdf.add_font("Segoe", "I", r"C:\Windows\Fonts\segoeuii.ttf")


def mc(h, text, **kw):
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, h, text, new_x="LMARGIN", new_y="NEXT", **kw)


def h1(text):
    pdf.ln(2)
    pdf.set_font("Segoe", "B", 16)
    pdf.set_text_color(*NAVY)
    mc(8, text)
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.6)
    pdf.line(18, pdf.get_y(), 192, pdf.get_y())
    pdf.ln(3)


def h2(text):
    pdf.ln(2)
    pdf.set_font("Segoe", "B", 12)
    pdf.set_text_color(*ACCENT)
    mc(6.5, text)
    pdf.ln(1)


def p(text):
    pdf.set_font("Segoe", "", 10.5)
    pdf.set_text_color(*INK)
    mc(5.4, text)
    pdf.ln(1.4)


def bullet(text):
    pdf.set_font("Segoe", "", 10.5)
    pdf.set_text_color(*INK)
    mc(5.4, "•  " + text)
    pdf.ln(0.6)


def quote(who, body):
    pdf.ln(1)
    pdf.set_font("Segoe", "B", 9)
    pdf.set_text_color(*NAVY)
    mc(5, who)
    pdf.set_font("Segoe", "", 10.5)
    pdf.set_text_color(*INK)
    pdf.set_fill_color(*CREAM)
    mc(5.3, body, fill=True)
    pdf.ln(2.2)


def row(cells, widths, bold=False, fill=False):
    pdf.set_font("Segoe", "B" if bold else "", 9)
    pdf.set_text_color(*NAVY if bold else INK)
    pdf.set_fill_color(232, 226, 214 if not fill else 232)
    if bold:
        pdf.set_fill_color(18, 38, 58)
        pdf.set_text_color(244, 240, 234)
    h = 7
    x0 = pdf.get_x()
    y0 = pdf.get_y()
    # compute height from wrapped text
    lines = []
    for c, w in zip(cells, widths):
        lines.append(pdf.multi_cell(w, 4.5, c, dry_run=True, output="LINES"))
    h = max(7, 4.5 * max(len(x) for x in lines) + 2)
    if y0 + h > 280:
        pdf.add_page()
        y0 = pdf.get_y()
    x = 18
    for c, w, ln in zip(cells, widths, lines):
        pdf.set_xy(x, y0)
        if bold:
            pdf.set_fill_color(18, 38, 58)
            pdf.set_text_color(244, 240, 234)
        else:
            pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(*INK)
        pdf.rect(x, y0, w, h, style="F" if bold else "D")
        pdf.set_xy(x + 1.2, y0 + 1)
        pdf.multi_cell(w - 2.4, 4.5, c, new_x="RIGHT", new_y="TOP")
        x += w
    pdf.set_xy(18, y0 + h)


# ----- cover -----
pdf.add_page()
pdf.set_fill_color(*NAVY)
pdf.rect(0, 0, 210, 78, style="F")
pdf.set_xy(18, 18)
pdf.set_font("Segoe", "", 10)
pdf.set_text_color(212, 181, 106)
pdf.cell(0, 6, "HACKATHON STAGIAIRES FY27  ·  PHASE 2")
pdf.set_xy(18, 28)
pdf.set_font("Segoe", "B", 26)
pdf.set_text_color(244, 240, 234)
pdf.multi_cell(174, 12, "TrustCampaign AI", new_x="LMARGIN", new_y="NEXT")
pdf.set_x(18)
pdf.set_font("Segoe", "", 12)
pdf.set_text_color(197, 208, 219)
pdf.multi_cell(174, 6, "Dossier de pitch\nTexte à dire, slides, conformité au guide", new_x="LMARGIN", new_y="NEXT")
pdf.set_xy(18, 88)
pdf.set_font("Segoe", "B", 12)
pdf.set_text_color(*NAVY)
pdf.cell(0, 7, "Labib Layachi  et  Mohammed Ayyadi")
pdf.ln(8)
pdf.set_font("Segoe", "", 11)
pdf.set_text_color(*INK)
p("Labib Layachi — IA et développement. 5e année Ingénierie IA et Data Science, EMSI Rabat.")
p("Mohammed Ayyadi — sécurité de la plateforme. 5e année Cybersécurité et Réseaux, EMSI Rabat-Agdal.")
p("Dépôt avant le 19 novembre 2026 à 9:00. Vidéo de 7 à 10 minutes. Deck PDF identique aux slides montrées dans la vidéo.")

h1("1. Ce que le guide exige")
bullet("Une seule vidéo, 7 à 10 minutes. Les deux sont visibles et prennent la parole.")
bullet("D'abord les participants, en français (2 à 4 min) : parcours, compétences, motivation, intérêt pour les thématiques, rôle de chacun.")
bullet("Ensuite le projet, en anglais (5 à 6 min) : problème, utilisateurs, solution, expérience, valeur, faisabilité.")
bullet("Trois thématiques avec un vrai rôle : Salesforce, Responsible AI, Marketing Automation.")
bullet("Dire clairement ce qui est déjà fait et ce qui reste à faire. Montrer hypothèses, données, dépendances, limites, risques.")
bullet("Le PDF du deck doit être exactement le support vu dans la vidéo. Vidéo ≤ 600 Mo. Deck ≤ 5 Mo. Aucune donnée client.")

h1("2. Qui fait quoi")
p("Labib porte l'IA et le développement. Mohammed porte la sécurité. On ne mélange pas les deux tâches.")
bullet("Labib : pipeline NLP, modèle qui choisit à qui écrire, rédaction par le LLM, interface, API, connecteur Salesforce, 5 actions Agentforce, export Power BI.")
bullet("Mohammed : login JWT, rôles admin et member, isolation entre clients, protection des données personnelles dans les prompts, tests de sécurité.")

h1("3. Plan minuté")
p("Parole écrite : environ 5 min 35. La démo à l'écran allonge la prise 3. Viser 7 min 30, jamais plus de 10. Si la vidéo est trop courte, on allonge la démo, on n'invente pas de texte.")
widths = [22, 28, 22, 78, 24]
row(["Temps", "Qui", "Langue", "Contenu", "Durée"], widths, bold=True)
rows = [
    ["0:00", "Labib", "FR", "Intro de l'équipe", "0:15"],
    ["0:15", "Labib", "FR", "Parcours, motivation Salesforce, rôle IA", "0:50"],
    ["1:05", "Mohammed", "FR", "Parcours, motivation sécurité, rôle", "0:55"],
    ["2:00", "Labib", "EN", "Slides 03-04. Projet, problème, solution", "0:55"],
    ["2:55", "Mohammed", "EN", "Slides 05-06. Sécurité et Responsible AI", "0:55"],
    ["3:50", "Labib", "EN", "Slides 07-08. Salesforce, démo, chiffres", "0:55"],
    ["4:45", "Mohammed", "EN", "Slides 09-11. Preuves, suite, conclusion", "0:50"],
]
for r in rows:
    row(r, widths)

h1("4. Français — texte à dire")
quote(
    "Labib  ·  0:15  ·  slide 01",
    "Bonjour. Nous sommes Labib Layachi et Mohammed Ayyadi, l'équipe TrustCampaign AI, présélectionnée pour la phase 2 du Hackathon Stagiaires FY27. Notre projet prépare des campagnes marketing avec un contrôle de sécurité avant toute action. On se présente en deux minutes, puis on passe au projet, en anglais.",
)
quote(
    "Labib  ·  0:50  ·  slide 02",
    "Je m'appelle Labib Layachi. Je suis élève ingénieur en cinquième année à l'EMSI Rabat, en Intelligence Artificielle et Data Science.\n\n"
    "Mon parcours : deux stages qui m'ont beaucoup servi pour ce projet. Chez Sanlam Assurance, j'ai développé une application de gestion des crédits et un assistant RAG, c'est-à-dire un LLM qui répond à partir des contrats de l'entreprise. Chez Intellcap, j'ai construit un pipeline de données IoT et des modèles de machine learning pour détecter des anomalies et faire des prévisions. Mes outils : Python, SQL, le NLP, les LLM, les APIs et Power BI. J'ai aussi une certification en agents d'IA générative, chez Oracle.\n\n"
    "Ma motivation pour ce hackathon : Salesforce. C'est là que vivent les contacts, les consentements et les campagnes de la plupart des entreprises. Et avec Agentforce, Salesforce peut maintenant appeler des agents IA. Je voulais construire un agent qu'on puisse brancher là-dessus, avec des règles et des limites, pas un chatbot de plus.\n\n"
    "Dans l'équipe, je m'occupe de l'IA et du développement : le traitement du texte des briefs, le modèle qui choisit à qui on écrit, la rédaction par le LLM, l'interface et l'API. Et c'est moi qui ai conçu le connecteur Salesforce : les cinq actions que Agentforce peut appeler, et l'export des résultats vers Power BI.",
)
quote(
    "Mohammed  ·  0:55  ·  slide 02",
    "Je m'appelle Mohammed Ayyadi. Je suis élève ingénieur en cinquième année à l'EMSI Rabat-Agdal, en Cybersécurité et Réseaux. Ma spécialité, c'est la sécurité défensive : détecter les attaques et protéger les systèmes.\n\n"
    "Mon parcours : j'ai développé LightEDR, un outil de détection pour Windows, construit de zéro. En stage chez NextDefense, j'ai déployé un SIEM Microsoft Sentinel avec des règles de détection d'attaques. Et chez Bousana Cars, j'ai conçu une plateforme web sécurisée dès la conception : mots de passe hachés, jetons JWT avec rotation, journal d'audit infalsifiable, plus de deux cents tests, validée par un scan de sécurité OWASP.\n\n"
    "Ma motivation : l'IA générative, c'est une nouvelle porte d'entrée pour les attaquants. Un prompt, c'est une donnée envoyée par un utilisateur, comme un formulaire. Et aujourd'hui presque personne ne la contrôle. Les thèmes Responsible AI et données clients Salesforce, c'est pour moi du contrôle d'accès et de la protection des données : c'est mon métier.\n\n"
    "Dans l'équipe, je m'occupe de la sécurité : l'authentification JWT et les rôles, la séparation entre les organisations, la protection des données personnelles dans les prompts, la sécurité de la plateforme, et les tests qui prouvent que tout cela fonctionne.\n\n"
    "Place au projet, en anglais.",
)

h1("5. Anglais — texte à dire")
p("Ordre : Labib, Mohammed, Labib, Mohammed. Phrases courtes. Ne pas dire que le produit envoie un message.")
quote(
    "Labib  ·  slides 03 et 04  ·  0:55",
    "Now, let me present our project in English.\n\n"
    "Every day, marketing teams write campaigns with AI. It is fast, but it is risky: one bad brief, one personal data leak, one false promise, and the damage is done. We wanted to fix this.\n\n"
    "TrustCampaign AI is a marketing automation agent with a security gate. It prepares campaigns. It never sends them without a human.\n\n"
    "The problem: AI writes campaigns fast, but not safely, and most campaigns go to everyone, when only fourteen percent of people respond.\n\n"
    "Our solution has three steps. One: import contacts with consent. Two: score the contacts with a machine learning model, and keep only the people likely to reply. Three: the AI writes the message for one channel, email or SMS, after a security check. The result is approved, needs review, or blocked.\n\n"
    "My task is the AI and the development: the NLP pipeline that reads the brief, the scoring model, the AI writer, the web interface and the API.\n\n"
    "Mohammed will explain the security.",
)
quote(
    "Mohammed  ·  slides 05 et 06  ·  0:55",
    "In our architecture, the security check comes before the AI writer. We look for three dangers in the brief: attacks on the model, like \"ignore previous instructions\"; personal data, like emails or bank numbers; and forbidden promises, like a guaranteed return. If the brief is dangerous, the AI never runs. If it is safe, the AI writes, and we check the output again. Personal data is always replaced by a token.\n\n"
    "My task is the security of the platform: login with JWT tokens, the admin and member roles, isolation between clients so each company sees only its own data, protection of personal data in the prompts, and the security tests.\n\n"
    "This is our Responsible AI: a gate before and after the model, a human who approves every draft, and every decision saved with its reasons.\n\n"
    "Labib will show you the product and the Salesforce part.",
)
quote(
    "Labib  ·  slides 07 et 08  ·  0:55",
    "Salesforce is the source of truth for contacts and consent. I built the connector and the five actions that Agentforce can call: generate a campaign, scan a text, get performance, check eligibility, and run a targeted campaign. So a Salesforce user can launch a safe campaign from inside Salesforce.\n\n"
    "In the interface: an empty account, then sample data, sixteen contacts, labeled \"sample data\", nothing sent. A hostile brief: blocked. A brief with an email inside: the email becomes a token, needs review. A safe brief: approved, still a draft, until a human validates.\n\n"
    "The results of the targeting: on Kaggle test data, response goes from fourteen to fifty-five percent, with three hundred and ninety-five fewer messages. And the performance is exported to Power BI. Test results, not client results.\n\n"
    "Mohammed will close.",
)
quote(
    "Mohammed  ·  slides 09, 10 et 11  ·  0:50",
    "On the security side: on one hundred and twenty test briefs, our filter made zero mistakes. For legal and security teams, that means a check before the AI, a record of every finding, and consent you can show.\n\n"
    "Done today: the full pipeline, login and roles, client isolation, targeting, the interface, the Salesforce connector, Power BI exports, and one hundred and nineteen passing tests. Next: a real sending channel with human approval, a real Salesforce account, and a production AI model. Main risk: the filter must be re-tested on each client's briefs.\n\n"
    "TrustCampaign AI is not a chatbot. It is a marketing agent with a stop button. Thank you.",
)

h1("6. Les 11 slides")
slides = [
    ("01  Titre", "Labib, français", "TrustCampaign AI. On prépare chaque campagne. On bloque ce qui ne doit pas partir. 0 message envoyé par le produit."),
    ("02  Équipe", "Les deux, français", "Labib : IA et développement, EMSI Rabat. Mohammed : sécurité de la plateforme, EMSI Rabat-Agdal. Chacun dit son parcours, sa motivation et son rôle."),
    ("03  Problem & users", "Labib, anglais", "L'IA écrit vite, mais un brief peut tromper le modèle, des données personnelles partent dans le prompt, une fausse promesse peut sortir. 14 % de réponses si on écrit à tout le monde. Concernés : marketing, legal, sécurité, équipe qui livre aux clients."),
    ("04  Solution", "Labib, anglais", "Trois étapes : contacts avec consentement, score de ceux qui vont répondre, message après contrôle. Résultat : approved, needs review, ou blocked. Blocked = rien n'est envoyé. Approved reste un brouillon."),
    ("05  How it works", "Mohammed, anglais", "Le contrôle passe avant le modèle. Trois dangers : attaque, donnée personnelle, promesse interdite. Si c'est dangereux, l'IA ne démarre pas. Sinon on réécrit les données en jetons, puis on contrôle le texte produit."),
    ("06  Three themes", "Mohammed, anglais", "Responsible AI : contrôle avant et après, un humain valide, chaque décision est enregistrée. Salesforce et Marketing Automation sont détaillés juste après, par Labib."),
    ("07  Experience", "Labib, anglais", "Salesforce est la source des contacts et du consentement. Cinq actions Agentforce : generate, scan, performance, eligibility, targeted run. Démo : compte vide, données d'exemple, brief hostile bloqué, email masqué, brief sûr approuvé mais toujours un brouillon."),
    ("08  Evidence", "Labib, anglais", "Sur le test Kaggle : 14 % vers 55 %, 395 messages en moins. Export Power BI. Résultats de test, pas des résultats clients."),
    ("09  Value", "Mohammed, anglais", "Sécurité : 0 erreur du filtre sur 120 briefs de test. Pour legal et sécurité : un contrôle avant l'IA, une trace de chaque alerte, un consentement qu'on peut montrer."),
    ("10  Feasibility", "Mohammed, anglais", "Fait : pipeline, login, rôles, isolation, ciblage, interface, connecteur Salesforce, Power BI, 119 tests. Ensuite : un vrai canal d'envoi avec validation humaine, un vrai compte Salesforce, un modèle d'IA de production. Risque : retester le filtre sur les briefs de chaque client."),
    ("11  Close", "Mohammed, anglais", "Ce n'est pas un chatbot. C'est un agent marketing avec un bouton stop."),
]
for title, who, body in slides:
    h2(title + "  —  " + who)
    p(body)

h1("7. Dire / ne pas dire")
bullet("Dire : 0 message envoyé. 14,2 % puis 55,1 % sur le test Kaggle. 395 messages en moins. Filtre à 1,00 sur 120 briefs. 119 tests. Badge Estimation sous 200 réponses étiquetées.")
bullet("Ne pas dire : qu'on a envoyé des emails. « fois 4 chez nos clients ». Un gain en euros. « 100 % en production ». « SOTA ». « AutoML magique ».")
bullet("Salesforce : le connecteur et les 5 actions existent. Le test sur un vrai compte Salesforce est dans la suite, pas dans le réalisé.")

h1("8. Checklist avant le dépôt")
bullet("Durée totale entre 7 et 10 minutes.")
bullet("Français d'abord, anglais ensuite.")
bullet("Labib et Mohammed visibles et audibles, y compris quand l'autre parle.")
bullet("Le deck PDF est exactement celui filmé. Paysage, 11 pages, moins de 5 Mo.")
bullet("Démo uniquement sur les données d'exemple. Aucun contenu client.")
bullet("Noms de fichiers clairs, par exemple TrustCampaignAI_Layachi_Ayyadi_pitch.mp4 et TrustCampaignAI_Layachi_Ayyadi_deck.pdf.")
bullet("Dépôt avant le 19 novembre 2026 à 9:00. Garder la confirmation.")

pdf.output(OUT)
print(OUT)
