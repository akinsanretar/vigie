"""La mémoire longue : ce que Vigie retient de toi d'une conversation à l'autre."""
import json
import os

from config import FICHIER_MEMOIRE
from . import outil, texte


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
