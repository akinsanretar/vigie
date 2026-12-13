r"""Lance l'équipe de nuit. C'est ce fichier que le Planificateur de tâches Windows exécute chaque matin.

Lancer à la main :  .venv\Scripts\python nuit.py
"""
from config import GROQ_KEY
from equipe import stockage

if __name__ == "__main__":
    if not GROQ_KEY:
        stockage.journal("Clé Groq absente du fichier .env : la nuit n'a pas pu commencer.")
        raise SystemExit(1)
    from equipe.chef import lancer_nuit
    try:
        rapport = lancer_nuit()
    except Exception as e:                       # la nuit, une erreur ne doit pas passer inaperçue
        stockage.journal(f"Échec de la nuit : {e}")
        raise
    if rapport:
        for m in rapport["membres"]:
            print(f"{m['nom']} : {len(m.get('propositions', []))} proposition(s). {m.get('mot') or m.get('erreur')}")
