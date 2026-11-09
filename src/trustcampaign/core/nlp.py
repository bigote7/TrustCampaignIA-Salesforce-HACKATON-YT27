"""Lecture NLP du brief : langue, intention, ton, mots-clés, lisibilité.

Le modèle est volontairement local et explicable. Il sert à orienter
le message et le reporting, pas à décider seul de l'envoi.
"""

from __future__ import annotations

import re

from trustcampaign.core.models import NlpProfile

_FR_STOPS = {
    "avec", "dans", "des", "les", "une", "pour", "votre", "vous", "nous",
    "cette", "cela", "dans", "plus", "sans", "tout", "tous", "leur", "leurs",
    "aux", "par", "sur", "est", "sont", "que", "qui", "dont", "pas",
}
_EN_STOPS = {
    "the", "and", "for", "with", "your", "this", "that", "from", "have",
    "are", "was", "were", "you", "our", "not",
}

_INTENTS: dict[str, tuple[str, ...]] = {
    "winback": ("longtemps", "manquez", "réactivation", "reactivation", "inactif", "revenir", "retour"),
    "upsell": ("premium", "upgrade", "exclusif", "monter", "supérieure", "superieure", "option"),
    "acquisition": ("découvrir", "decouvrir", "essai", "inscription", "webinar", "nouveau", "démo", "demo"),
    "retention": ("merci", "fidél", "fidel", "rester", "communauté", "communaute", "témoignage", "temoignage"),
    "nurture": ("guide", "conseil", "pédagog", "pedagog", "comment", "astuce", "accompagn"),
}

_TONE_MARKERS = {
    "urgent": ("dernier", "aujourd", "vite", "expire", "limité", "limite", "maintenant"),
    "empathetic": ("merci", "ensemble", "accompagn", "aider", "simplement"),
    "promotional": ("offre", "promo", "réduction", "reduction", "exclusif", "remise"),
}


def keyword_intent(text: str) -> str:
    """Intention par mots-clés. Sert de baseline à comparer au modèle."""
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]*", text or "")
    return _intent([word.casefold() for word in words])


def analyze(text: str) -> NlpProfile:
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]*", text or "")
    folded = [word.casefold() for word in words]
    return NlpProfile(
        language=_language(folded),
        intent=_resolve_intent(text or "", folded),
        tone=_tone(folded),
        keywords=_keywords(folded),
        readability=_readability(text or ""),
    )


def _language(words: list[str]) -> str:
    french = sum(word in _FR_STOPS for word in words)
    english = sum(word in _EN_STOPS for word in words)
    if english > french:
        return "en"
    return "fr"


def _resolve_intent(text: str, words: list[str]) -> str:
    from trustcampaign.core.intent_model import predict_saved

    learned = predict_saved(text)
    if learned:
        return learned
    return _intent(words)


def _intent(words: list[str]) -> str:
    blob = " ".join(words)
    scores = {
        label: sum(1 for stem in stems if any(word.startswith(stem) for word in words) or stem in blob)
        for label, stems in _INTENTS.items()
    }
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "unknown"
    return best


def _tone(words: list[str]) -> str:
    scores = {
        label: sum(1 for stem in stems if any(word.startswith(stem) for word in words))
        for label, stems in _TONE_MARKERS.items()
    }
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "informative"
    return best


def _keywords(words: list[str]) -> list[str]:
    counts: dict[str, int] = {}
    for word in words:
        if len(word) < 4 or word in _FR_STOPS or word in _EN_STOPS:
            continue
        counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts, key=lambda word: (-counts[word], word))
    return ranked[:6]


def _readability(text: str) -> float:
    sentences = [part for part in re.split(r"[.!?]+", text) if part.strip()]
    words = re.findall(r"[A-Za-zÀ-ÿ0-9']+", text)
    if not words:
        return 0.0
    average = len(words) / max(len(sentences), 1)
    score = 100 - abs(average - 18) * 3
    return round(max(0.0, min(100.0, score)), 1)
