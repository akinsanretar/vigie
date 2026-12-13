"""La mémoire longue : ce que Vigie retient de toi d'une conversation à l'autre."""
import json
import os
from datetime import datetime, timedelta

from config import FICHIER_HISTORIQUE, FICHIER_MEMOIRE
from . import entier, outil, texte


def charger_memoire():
    if os.path.exists(FICHIER_MEMOIRE):
        with open(FICHIER_MEMOIRE, encoding="utf-8") as f:
            return json.load(f)
    return []


def enregistrer_memoire(memoire):
    with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
        json.dump(memoire, f, ensure_ascii=False, indent=1)


@outil("Enregistre durablement une information sur l'utilisateur "
       "(portefeuille, goûts, habitudes, proches, projets) pour les prochaines conversations.",
       fait=texte("Le fait à retenir, en une phrase courte. Précise s'il suit ou s'il détient un titre. "
                  "Ex : Suit les actions Apple et Nvidia (ne les détient pas)."))
def se_souvenir(fait):
    memoire = charger_memoire()
    if fait not in memoire:
        memoire.append(fait)
        enregistrer_memoire(memoire)
    return {"ok": True, "faits_en_memoire": len(memoire)}


@outil("Supprime de la mémoire un fait devenu faux ou que l'utilisateur veut faire oublier.",
       recherche=texte("Un ou plusieurs mots du fait à oublier, ex : Nvidia"))
def oublier_fait(recherche):
    memoire = charger_memoire()
    gardes = [f for f in memoire if recherche.lower() not in f.lower()]
    oublies = [f for f in memoire if f not in gardes]
    if not oublies:
        return {"erreur": f"Aucun souvenir ne contient « {recherche} »", "memoire": memoire}
    enregistrer_memoire(gardes)
    return {"ok": True, "oublies": oublies}


# ---------- L'HISTORIQUE DES CONVERSATIONS ----------
# Deux mémoires différentes :
# - la mémoire longue (ci-dessus) : quelques faits durables, relus à CHAQUE question ;
# - l'historique (ici) : tout le fil des échanges, sauvegardé sur le disque. Le cerveau n'en reçoit
#   que la fin (sinon chaque question coûterait de plus en plus cher et serait plus lente),
#   mais il peut y chercher un sujet plus ancien avec l'outil retrouver_conversation.
MESSAGES_SUR_DISQUE = 1000   # au-delà, les plus anciens messages sont effacés
FORMAT_DATE = "%d/%m/%Y %H:%M"


def charger_historique():
    if os.path.exists(FICHIER_HISTORIQUE):
        try:
            with open(FICHIER_HISTORIQUE, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return []   # fichier abîmé : on repart de zéro plutôt que de planter
    return []


def sauver_historique(historique):
    if len(historique) > MESSAGES_SUR_DISQUE:
        debut = len(historique) - MESSAGES_SUR_DISQUE
        # on coupe toujours juste avant une question, jamais au milieu d'un échange
        while debut < len(historique) and historique[debut]["role"] != "user":
            debut += 1
        historique = historique[debut:]
    leger = []
    for m in historique:   # les résultats d'outils sont longs : on n'en garde qu'un extrait sur le disque
        if m["role"] == "tool" and len(m.get("content", "")) > 2000:
            m = {**m, "content": m["content"][:2000] + " …"}
        leger.append(m)
    temporaire = FICHIER_HISTORIQUE + ".tmp"
    with open(temporaire, "w", encoding="utf-8") as f:
        json.dump(leger, f, ensure_ascii=False)
    os.replace(temporaire, FICHIER_HISTORIQUE)   # écriture en deux temps : jamais de fichier à moitié écrit


def echanges(historique, depuis_separation=False):
    """Résume le fil en échanges lisibles : [{quand, question, reponse}]."""
    if depuis_separation:
        dernier = max((i for i, m in enumerate(historique) if m["role"] == "separation"), default=-1)
        historique = historique[dernier + 1:]
    liste = []
    for m in historique:
        if m["role"] == "user":
            liste.append({"quand": m.get("quand", ""), "question": m["content"], "reponse": ""})
        elif m["role"] == "assistant" and not m.get("tool_calls") and liste:
            liste[-1]["reponse"] = m.get("content", "")
    return liste


@outil("Cherche dans l'historique de vos conversations passées (jours ou semaines précédents) "
       "quand l'utilisateur fait référence à un échange que tu ne vois plus : « ce qu'on disait hier sur... », "
       "« la présentation de la semaine dernière », « rappelle-moi ce que tu m'avais conseillé ».",
       recherche=texte("Un ou plusieurs mots du sujet, ex : Smart Tribune, présentation, Londres"),
       jours=entier("Facultatif. Jusqu'à combien de jours en arrière (30 par défaut).", facultatif=True))
def retrouver_conversation(recherche, jours=30):
    limite = datetime.now() - timedelta(days=int(jours))
    mots = [m for m in recherche.lower().split() if len(m) > 2] or [recherche.lower()]
    trouves = []
    for e in echanges(charger_historique()):
        try:
            if e["quand"] and datetime.strptime(e["quand"], FORMAT_DATE) < limite:
                continue
        except ValueError:
            pass
        texte_echange = f"{e['question']} {e['reponse']}".lower()
        score = sum(m in texte_echange for m in mots)
        if score:
            trouves.append((score, e))
    trouves.sort(key=lambda t: t[0], reverse=True)   # le tri garde l'ordre chronologique à score égal
    meilleurs = [e for _, e in trouves[:8]]
    if not meilleurs:
        return {"resultat": f"Rien trouvé sur « {recherche} » dans les {jours} derniers jours."}
    return {"echanges": [{**e, "reponse": e["reponse"][:500]} for e in meilleurs]}
