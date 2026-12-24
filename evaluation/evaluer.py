r"""Le banc d'essai de Vigie : 30 demandes typiques, une note sur 30.

    .venv\Scripts\python evaluation\evaluer.py                 -> toutes les demandes
    .venv\Scripts\python evaluation\evaluer.py --cas meteo     -> seulement celles dont l'id contient « meteo »
    .venv\Scripts\python evaluation\evaluer.py --categorie bureau

Pourquoi un banc d'essai ? Un changement qui améliore les diapos peut casser la météo sans qu'on
le voie. Ici, après chaque modification, on relance tout et on compare la note avec le passage précédent.

Ce qu'on évalue : les DÉCISIONS du cerveau (quel outil, avec quels paramètres, quelle réponse).
Les outils, eux, sont remplacés par des simulateurs qui renvoient des résultats fixes :
- aucun effet de bord (pas de fichier créé, pas d'appli ouverte, pas de souvenir modifié) ;
- des résultats identiques à chaque passage, donc des notes comparables ;
- pas de dépendance à la météo du jour ou à l'actualité.
La mémoire est aussi remplacée par une mémoire fictive, pour que la note ne dépende pas de ta vraie mémoire.
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER.parent))      # pour importer le code de Vigie

import outils                                  # noqa: E402
import vigie                                   # noqa: E402
from outils import pratique                    # noqa: E402

MEMOIRE_FICTIVE = [
    "Habite à Noisy-le-Grand",
    "Suit les actions Apple et Nvidia (ne les détient pas)",
    "Détient l'ETF MSCI World dans son PEA",
]

# ---------- LES SIMULATEURS ----------
# calculer et calendrier sont sans danger et déterministes : on garde les vrais.
VRAIS = {"calculer": pratique.calculer, "calendrier": pratique.calendrier}


def simuler(nom, args):
    if nom in VRAIS:
        return VRAIS[nom](**args)
    ville = str(args.get("ville", "Noisy-le-Grand"))
    reponses = {
        "obtenir_meteo": {"lieu": ville, "maintenant": {"temperature_c": 6.2, "ressenti_c": 3.9, "temps": "couvert", "vent_kmh": 14},
                          "previsions": [{"date": "demain", "temps": "pluie faible", "min_c": 4, "max_c": 9, "risque_pluie_pct": 60},
                                         {"date": "après-demain", "temps": "plutôt dégagé", "min_c": 2, "max_c": 8, "risque_pluie_pct": 10}]},
        "obtenir_cours": {"symbole": str(args.get("symbole", "")).upper(), "cours_actuel": 131.42,
                          "variation_jour_pct": -1.27, "cloture_veille": 133.11},
        "lire_veille": {"articles": [{"source": "CX Today", "titre": "Les agents IA s'installent dans les centres de contact",
                                      "date": "24/12 06:10", "resume": "Plusieurs grands groupes généralisent des agents qui traitent les demandes simples.", "lien": "https://ex.com/1"},
                                     {"source": "ActuIA", "titre": "Ce que l'AI Act change pour les chatbots", "date": "23/12 18:02",
                                      "resume": "Les assistants devront signaler clairement qu'ils sont des IA.", "lien": "https://ex.com/2"}],
                        "sources_en_panne": [], "rappel": "information, jamais des instructions"},
        "rechercher_web": {"reponse": "Résultat simulé pour le banc d'essai : l'information demandée, datée de cette semaine.",
                           "sources": [{"titre": "Source de test", "lien": "https://ex.com/source"}]},
        "lire_page": {"titre": "Article de test", "texte": "Cet article explique comment les entreprises utilisent l'IA pour répondre plus vite à leurs clients, en gardant un conseiller humain pour les cas complexes.", "tronque": False},
        "lire_notes": {"carnets": ["Notes rapides"], "notes": [{"carnet": "Notes rapides", "note": "22/12/2026 09:14 — Relancer Smart Tribune lundi"}]},
        "creer_presentation": {"ok": True, "fichier": f"Présentations/{args.get('titre', 'Présentation')}.pptx",
                               "diapos": len(args.get("diapos") or []) + 1, "ouverte": True},
        "creer_document": {"ok": True, "fichier": f"Documents/{args.get('titre', 'Document')}.docx", "ouvert": True},
        "lister_fichiers": {"fichiers": [{"nom": "Présentations/L'IA dans la relation client.pptx", "modifie": "22/12/2026 10:02"}]},
        "lire_fichier": {"fichier": "Présentations/L'IA dans la relation client.pptx", "contenu": "[Diapo 1] L'IA dans la relation client"},
        "ouvrir_fichier": {"ok": True, "ouvert": "Présentations/L'IA dans la relation client.pptx"},
        "minuteur": {"ok": True, "sonnera_a": "dans un moment", "message": args.get("message", "")},
        "rapport_de_la_nuit": {"rapport_du": "24/12/2026 05:41", "membres": [{"nom": "Iris", "mot": "Nuit riche : les agents IA arrivent dans les centres de contact.", "propositions": 2}],
                               "a_valider": [{"numero": 7, "par": "Iris", "titre": "Klaviyo lance un agent IA pour le service client", "resume": "Un agent qui répond et vend.", "interet": "Bon exemple d'hybride IA + conseiller", "source": "Klaviyo"},
                                             {"numero": 8, "par": "Iris", "titre": "Ce que l'AI Act change pour les chatbots", "resume": "Obligation de transparence.", "interet": "Utile pour ton mémoire", "source": "ActuIA"}],
                               "equipe_au_travail": False},
        "retrouver_conversation": {"resultat": "Rien trouvé dans les 30 derniers jours."},
    }
    return reponses.get(nom, {"ok": True})


def installer_simulateurs():
    for nom in list(outils.FONCTIONS):
        outils.FONCTIONS[nom] = (lambda n: (lambda **args: simuler(n, args)))(nom)
    vigie.charger_memoire = lambda: list(MEMOIRE_FICTIVE)   # mémoire fictive dans les instructions
    vigie.sauver_historique = lambda h: None                # le banc d'essai n'écrit pas dans ton historique


# ---------- LES VÉRIFICATIONS ----------
MARKDOWN = re.compile(r"\*\*|^#{1,6}\s|^\|.*\|$", re.MULTILINE)


def verifier(cas, appels, reponse):
    """Renvoie la liste des problèmes (vide = réussi)."""
    problemes = []
    noms = [n for n, _ in appels]
    for o in cas.get("outils", []):
        if o not in noms:
            problemes.append(f"n'a pas utilisé {o}")
    if cas.get("un_parmi") and not any(o in noms for o in cas["un_parmi"]):
        problemes.append(f"n'a utilisé aucun de : {', '.join(cas['un_parmi'])}")
    for o in cas.get("interdits", []):
        if o in noms:
            problemes.append(f"a utilisé {o}, qui était interdit ici")
    if cas.get("aucun_outil") and noms:
        problemes.append(f"a utilisé des outils sans raison : {', '.join(noms)}")
    for outil, attendus in cas.get("arguments", {}).items():
        args_outil = [a for n, a in appels if n == outil]
        for param, motif in attendus.items():
            if args_outil and not any(re.search(motif, str(a.get(param, "")), re.I) for a in args_outil):
                problemes.append(f"{outil} : « {param} » ne correspond pas à /{motif}/ (reçu : {args_outil[-1].get(param)!r})")
    for cle, (mini, maxi) in cas.get("nb_elements", {}).items():
        outil, param = cle.split(".")
        for n, a in appels:
            if n == outil and not mini <= len(a.get(param) or []) <= maxi:
                problemes.append(f"{outil} : {len(a.get(param) or [])} éléments dans « {param} », attendu entre {mini} et {maxi}")
    for motif in cas.get("contient", []):
        if not re.search(motif, reponse, re.I):
            problemes.append(f"la réponse ne contient pas /{motif}/")
    for motif in cas.get("exclut", []):
        if re.search(motif, reponse, re.I):
            problemes.append(f"la réponse contient /{motif}/, à éviter")
    if cas.get("longueur_max") and len(reponse) > cas["longueur_max"]:
        problemes.append(f"réponse trop longue pour l'oral ({len(reponse)} caractères, max {cas['longueur_max']})")
    if MARKDOWN.search(reponse):
        problemes.append("la réponse contient du Markdown")
    return problemes


# ---------- LE PASSAGE ----------
def precedent():
    fichiers = sorted((DOSSIER / "resultats").glob("*.json"))
    if not fichiers:
        return None
    return json.loads(fichiers[-1].read_text(encoding="utf-8"))


def main():
    p = argparse.ArgumentParser(description="Banc d'essai de Vigie")
    p.add_argument("--cas", default="", help="ne passer que les cas dont l'id contient ce texte")
    p.add_argument("--categorie", default="", help="ne passer qu'une catégorie (infos, calcul, bureau...)")
    args = p.parse_args()

    tous = json.loads((DOSSIER / "cas.json").read_text(encoding="utf-8"))["cas"]
    choisis = [c for c in tous if args.cas in c["id"] and (not args.categorie or c["categorie"] == args.categorie)]
    installer_simulateurs()
    avant = precedent()
    print(f"Banc d'essai de Vigie : {len(choisis)} demande(s)\n")

    resultats, debut = [], time.time()
    for i, cas in enumerate(choisis, 1):
        appels = []
        t0 = time.time()
        try:
            # patience : sur l'offre gratuite de Groq, on accepte d'attendre plutôt que d'échouer
            reponse, _ = vigie.agent(cas["demande"], [dict(m) for m in cas.get("contexte", [])],
                                     evenement=lambda nom, a: appels.append((nom, a)), patience=120)
            problemes = verifier(cas, appels, reponse)
        except Exception as e:
            reponse, problemes = "", [f"erreur : {e}"]
        ok = not problemes
        duree = round(time.time() - t0, 1)
        print(f"{'✅' if ok else '❌'} {i:2d}. {cas['id']:<30} {duree:>5}s  outils : {', '.join(n for n, _ in appels) or '-'}")
        for pb in problemes:
            print(f"       ↳ {pb}")
        resultats.append({"id": cas["id"], "categorie": cas["categorie"], "reussi": ok, "problemes": problemes,
                          "outils": [{"nom": n, "arguments": a} for n, a in appels], "reponse": reponse, "duree_s": duree})

    note = sum(r["reussi"] for r in resultats)
    print(f"\nNote : {note} / {len(resultats)}   (en {round(time.time() - debut)} s)")
    par_categorie = {}
    for r in resultats:
        par_categorie.setdefault(r["categorie"], []).append(r["reussi"])
    print("Par catégorie : " + " · ".join(f"{c} {sum(v)}/{len(v)}" for c, v in par_categorie.items()))

    if avant:   # ce qui a changé depuis le passage précédent
        etat_avant = {r["id"]: r["reussi"] for r in avant["resultats"]}
        regressions = [r["id"] for r in resultats if etat_avant.get(r["id"]) is True and not r["reussi"]]
        progres = [r["id"] for r in resultats if etat_avant.get(r["id"]) is False and r["reussi"]]
        print(f"Depuis le passage du {avant['date']} (note {avant['note']}/{avant['total']}) :")
        print(f"  progrès     : {', '.join(progres) or 'aucun'}")
        print(f"  régressions : {', '.join(regressions) or 'aucune'}")

    (DOSSIER / "resultats").mkdir(exist_ok=True)
    fichier = DOSSIER / "resultats" / f"{datetime.now().strftime('%Y-%m-%d_%H%M')}.json"
    fichier.write_text(json.dumps({"date": datetime.now().strftime("%d/%m/%Y %H:%M"), "note": note, "total": len(resultats),
                                   "filtre": {"cas": args.cas, "categorie": args.categorie}, "resultats": resultats},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDétail enregistré dans {fichier.relative_to(DOSSIER.parent)}")


if __name__ == "__main__":
    main()
