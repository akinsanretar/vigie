"""Réglages communs de Vigie : les clés, les dossiers, les modèles.

Tout ce qui est partagé entre plusieurs fichiers vit ici, à un seul endroit.
Changer de modèle ou de dossier de travail ne demande donc qu'une seule modification.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# ---------- LES CLÉS ----------
# load_dotenv lit le fichier .env posé à côté de ce script.
# Ce fichier n'est jamais envoyé sur GitHub : il est listé dans .gitignore.
DOSSIER = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(DOSSIER, ".env"))
GROQ_KEY = os.getenv("GROQ_API_KEY")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY")   # facultative : sans elle, seule la bourse est indisponible

# ---------- LES MODÈLES ----------
# Le premier est utilisé d'habitude. Si Groq le refuse (trop de demandes, panne),
# Vigie bascule sur le suivant au lieu de tomber en panne.
MODELES = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
# Effort de réflexion du cerveau : "low" répond bien plus vite, et suffit pour un assistant vocal.
EFFORT = "low"

# ---------- LES FICHIERS ----------
FICHIER_MEMOIRE = os.path.join(DOSSIER, "memoire_vigie.json")         # les faits durables sur toi
FICHIER_HISTORIQUE = os.path.join(DOSSIER, "historique_vigie.json")   # le fil de vos conversations

# L'espace de travail : le SEUL dossier où Vigie a le droit d'écrire.
# Attention : Windows ne distingue pas les majuscules. « Documents\Vigie » serait le même dossier
# que « Documents\vigie », celui du code ! D'où un nom différent.
ESPACE = Path.home() / "Documents" / "Espace Vigie"
DOSSIERS = {
    "notes": ESPACE / "Notes",
    "presentations": ESPACE / "Présentations",
    "documents": ESPACE / "Documents",
}
