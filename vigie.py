"""Vigie — assistant personnel IA, version ordinateur (mode texte).

Lancer :  python vigie.py
Quitter : tape « quitter »
"""
import json
import os

import requests
from dotenv import load_dotenv

# ---------- LES CLÉS ----------
# load_dotenv lit le fichier .env, posé à côté de ce script.
# Ce fichier n'est jamais envoyé sur GitHub : il est listé dans .gitignore.
load_dotenv()
GROQ_KEY = os.getenv("GROQ_API_KEY")
FINNHUB_KEY = os.getenv("FINNHUB_API_KEY")
if not GROQ_KEY or not FINNHUB_KEY:
    raise SystemExit("Clés manquantes : copie .env.example en .env et colle tes clés dedans.")

# La mémoire est un fichier permanent, à côté du script (lui aussi exclu de GitHub).
DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_MEMOIRE = os.path.join(DOSSIER, "memoire_vigie.json")
MODELE = "openai/gpt-oss-120b"


# ---------- LES MAINS (outils) ----------
def obtenir_cours(symbole):
    d = requests.get("https://finnhub.io/api/v1/quote",
                     params={"symbol": symbole, "token": FINNHUB_KEY}, timeout=15).json()
    if d.get("c", 0) == 0:
        return {"erreur": f"Aucune donnée pour {symbole}"}
    return {"symbole": symbole, "cours_actuel": d["c"],
            "variation_jour_pct": d["dp"], "cloture_veille": d["pc"]}


# ---------- LA MÉMOIRE LONGUE (d'une conversation à l'autre) ----------
def charger_memoire():
    if os.path.exists(FICHIER_MEMOIRE):
        with open(FICHIER_MEMOIRE, encoding="utf-8") as f:
            return json.load(f)
    return []


def se_souvenir(fait):
    memoire = charger_memoire()
    if fait not in memoire:
        memoire.append(fait)
        with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
            json.dump(memoire, f, ensure_ascii=False, indent=1)
    return {"ok": True, "faits_en_memoire": len(memoire)}


# ---------- LES FICHES DES OUTILS (ce que le cerveau lit) ----------
outils = [
    {"type": "function", "function": {
        "name": "obtenir_cours",
        "description": "Donne le cours actuel d'une action américaine et sa variation du jour.",
        "parameters": {"type": "object",
            "properties": {"symbole": {"type": "string",
                "description": "Ticker boursier, ex : AAPL (Apple), NVDA (Nvidia)"}},
            "required": ["symbole"]}}},
    {"type": "function", "function": {
        "name": "se_souvenir",
        "description": "Enregistre durablement une information sur l'utilisateur "
                       "(portefeuille, goûts, habitudes) pour les prochaines conversations.",
        "parameters": {"type": "object",
            "properties": {"fait": {"type": "string",
                "description": "Le fait à retenir, en une phrase courte. Précise s'il suit ou s'il détient un titre. "
                               "Ex : Suit les actions Apple et Nvidia (ne les détient pas)."}},
            "required": ["fait"]}}},
]

# Le standard : relie le nom choisi par le cerveau à la vraie fonction Python
fonctions = {"obtenir_cours": obtenir_cours, "se_souvenir": se_souvenir}


# ---------- LES INSTRUCTIONS (reconstruites à chaque tour) ----------
def construire_instructions():
    faits = charger_memoire()
    souvenirs = "\n".join(f"- {f}" for f in faits) or "(rien pour l'instant)"
    return ("Tu es Vigie, l'assistant personnel de ton utilisateur. Réponds en français et tutoie-le. "
            "Utilise obtenir_cours dès qu'il te faut un cours : n'invente jamais un chiffre, "
            "et donne les valeurs exactes renvoyées par l'outil, sans arrondir. "
            "Quand l'utilisateur te donne une information durable sur lui, enregistre-la avec se_souvenir. "
            "N'enregistre jamais de mot de passe, de numéro de compte ni de donnée de santé. "
            "Distingue toujours les titres que l'utilisateur suit (il les surveille) de ceux qu'il détient (il les possède). "
            "Ne parle de portefeuille, de gain ou de perte pour lui que sur les titres qu'il a dit détenir. "
            "Si tu ne sais pas, présente simplement l'évolution des titres et demande-lui s'il les possède. "
            "Tu réponds dans un terminal qui affiche le texte brut : n'utilise jamais de Markdown "
            "(pas d'astérisques, pas de dièses, pas de tableaux). "
            "Fais des phrases courtes et, si besoin, des listes avec des tirets.\n\n"
            f"Ce que tu sais de ton utilisateur :\n{souvenirs}")


# ---------- LE CERVEAU ----------
def appeler_cerveau(messages):
    r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                      headers={"Authorization": f"Bearer {GROQ_KEY}"},
                      json={"model": MODELE, "messages": messages, "tools": outils},
                      timeout=60)
    if r.status_code != 200:
        raise Exception(f"Erreur {r.status_code} : {r.text}")
    return r.json()["choices"][0]["message"]


# ---------- LA BOUCLE : observer -> décider -> agir ----------
def agent(question, historique):
    """historique = la mémoire courte : les échanges de la conversation en cours."""
    historique = historique + [{"role": "user", "content": question}]
    for tour in range(5):
        messages = [{"role": "system", "content": construire_instructions()}] + historique
        reponse = appeler_cerveau(messages)
        if not reponse.get("tool_calls"):
            historique.append({"role": "assistant", "content": reponse["content"]})
            return reponse["content"], historique
        historique.append({"role": "assistant", "content": reponse.get("content") or "",
                           "tool_calls": reponse["tool_calls"]})
        for appel in reponse["tool_calls"]:
            nom = appel["function"]["name"]
            args = json.loads(appel["function"]["arguments"])
            print(f"  🔧 {nom}({args})")
            resultat = fonctions[nom](**args) if nom in fonctions else {"erreur": f"Outil inconnu : {nom}"}
            historique.append({"role": "tool", "tool_call_id": appel["id"],
                               "content": json.dumps(resultat, ensure_ascii=False)})
    return "Je n'ai pas réussi à conclure.", historique


# ---------- LA CONVERSATION ----------
def main():
    print("Vigie est prête. Pose ta question (ou tape « quitter »).")
    historique = []
    while True:
        try:
            question = input("\nToi > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"quitter", "exit", "q"}:
            break
        if not question:
            continue
        try:
            reponse, historique = agent(question, historique)
            print(f"\nVigie > {reponse}")
        except Exception as e:
            print(f"\n⚠️ Problème : {e}")
    print("\nÀ plus tard !")


if __name__ == "__main__":
    main()
