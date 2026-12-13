"""Petits outils communs pour parler à l'API de Groq."""
import re


def attente_conseillee(reponse):
    """Quand Groq répond 429 (« trop de demandes »), il dit combien de secondes attendre.
    On lit d'abord l'en-tête officiel retry-after, sinon la phrase « try again in 7.5s »."""
    try:
        return float(reponse.headers.get("retry-after"))
    except (TypeError, ValueError):
        pass
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?([\d.]+)s", reponse.text or "")
    if m:
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float(m.group(3))
    return None
