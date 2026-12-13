"""Les outils de l'équipe : ceux de la veilleuse (privés) et ceux de Vigie, la cheffe d'équipe."""
import threading
import webbrowser
from datetime import datetime

from equipe import stockage, synchro
from . import entier, outil, texte

MAX_PROPOSITIONS_PAR_NUIT = 5   # garanti par le code : la file ne déborde jamais


# ---------- Outil privé de la veilleuse ----------
@outil("Dépose UNE proposition de sujet dans la file de validation de ton utilisateur. "
       "Un appel par sujet.", prive=True,
       titre=texte("Titre court et précis, ex : Air France confie 30 % de ses demandes à un agent IA"),
       resume=texte("Le fait principal en 2 phrases, avec tes mots"),
       interet=texte("Pourquoi c'est utile pour lui, ou l'angle à prendre dans la newsletter, en 1 phrase"),
       source=texte("Nom du média ou du site"),
       lien=texte("Adresse de l'article"))
def proposer_sujet(titre, resume, interet, source, lien):
    deja = sum(1 for p in stockage.en_attente() if p["agent"] == stockage.AGENT_COURANT
               and p["cree"][:10] == datetime.now().strftime("%d/%m/%Y"))
    if deja >= MAX_PROPOSITIONS_PAR_NUIT:
        return {"erreur": f"Maximum atteint ({MAX_PROPOSITIONS_PAR_NUIT} propositions). Termine par ton mot du matin."}
    p = stockage.ajouter_proposition(type="sujet", titre=titre, resume=resume, interet=interet,
                                     source=source, lien=lien)
    if p is None:
        return {"erreur": "Ce lien a déjà été proposé une nuit précédente : choisis un autre sujet."}
    return {"ok": True, "numero": p["id"]}


# ---------- Outils de Vigie, la cheffe d'équipe ----------
@outil("Donne le point de l'équipe : le dernier rapport de nuit (ce que chaque membre a fait) "
       "et les propositions qui attendent sa décision, avec leur numéro.")
def rapport_de_la_nuit():
    synchro.synchroniser()   # en mode cloud : on récupère d'abord le travail de la nuit
    rapport = stockage.dernier_rapport()
    membres = [{"nom": m["nom"], "mot": m.get("mot") or f"en panne : {m.get('erreur')}",
                "propositions": len(m.get("propositions", []))} for m in (rapport or {}).get("membres", [])]
    attente = [{"numero": p["id"], "par": p["agent"], "titre": p["titre"], "resume": p["resume"],
                "interet": p.get("interet", ""), "source": p.get("source", "")} for p in stockage.en_attente()]
    return {"rapport_du": rapport["date"] if rapport else "aucun rapport pour l'instant",
            "membres": membres, "a_valider": attente,
            "equipe_au_travail": stockage.equipe_au_travail()}


@outil("Applique la décision de l'utilisateur sur une proposition de l'équipe : oui (retenue, rangée "
       "dans son carnet « Newsletter - sujets retenus ») ou non (écartée). Seulement s'il l'a dit clairement.",
       numero=entier("Numéro de la proposition, ex : 3. Utilise 0 pour toutes celles en attente."),
       decision=texte("« oui » ou « non »"))
def decider(numero, decision):
    oui = decision.strip().lower() in {"oui", "o", "yes", "retenir", "garder", "ok"}
    numeros = [p["id"] for p in stockage.en_attente()] if int(numero) == 0 else [int(numero)]
    faits = [p["titre"] for n in numeros if (p := stockage.decider(n, oui))]
    if not faits:
        return {"erreur": f"Aucune proposition n°{numero} en attente."}
    synchro.synchroniser_en_fond()   # en mode cloud : Iris doit connaître ta décision dès la nuit prochaine
    return {"ok": True, "decision": "retenu" if oui else "écarté", "propositions": faits,
            "reste_a_valider": len(stockage.en_attente())}


@outil("Lance tout de suite l'équipe de nuit (d'habitude elle travaille seule vers 5 h 30). "
       "Sur le PC, elle travaille en arrière-plan 1 à 3 minutes, puis Vigie prévient l'utilisateur. "
       "Si l'équipe vit sur GitHub, ouvre la page qui permet de la lancer.")
def lancer_equipe():
    if synchro.est_relie():
        # L'équipe vit sur GitHub : on ouvre la page où un bouton la lance tout de suite.
        page = synchro.adresse_web()
        if page:
            webbrowser.open(page + "/actions/workflows/nuit.yml")
        return {"info": "L'équipe travaille sur GitHub. J'ai ouvert la page : clique sur « Run workflow ». "
                        "Les propositions arriveront dans Vigie quelques minutes après."}
    if stockage.equipe_au_travail():
        return {"info": "L'équipe est déjà au travail."}
    threading.Thread(target=travailler_puis_prevenir, daemon=True).start()
    return {"ok": True, "info": "Équipe lancée. Tu seras prévenu à la fin."}


def travailler_puis_prevenir():
    from equipe.chef import lancer_nuit   # import ici : le chef a besoin du cerveau, qui a besoin des outils
    from . import pratique
    try:
        rapport = lancer_nuit()
    except Exception as e:
        stockage.journal(f"Échec de l'équipe : {e}")
        pratique.annoncer("L'équipe n'a pas pu travailler. Le détail est dans le journal.")
        return
    if rapport is None:
        return
    n = sum(len(m.get("propositions", [])) for m in rapport["membres"])
    pratique.annoncer(f"L'équipe a terminé : {n} proposition{'s' if n > 1 else ''} t'attend{'ent' if n > 1 else ''}."
                      if n else "L'équipe a terminé, sans nouvelle proposition cette fois.")
