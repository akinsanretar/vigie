"""Le chef d'orchestre de la nuit : fait travailler chaque membre, puis écrit le rapport."""
from cerveau import ECHEC, boucle
from outils import fiches
from . import stockage
from .membres import MEMBRES

# La nuit, personne n'attend : si Groq demande de ralentir, on accepte jusqu'à 3 minutes d'attente.
PATIENCE_NUIT = 180
# L'offre gratuite de Groq refuse une demande de plus de 8 000 « tokens » (morceaux de mots) :
# on garde la mémoire de travail sous 14 000 caractères, environ 4 500 tokens, consignes en plus.
BUDGET_NUIT = 14000
RELANCES = 2
RELANCE_SANS_PROPOSITION = ("Ta mission n'est pas terminée : tu n'as encore rien déposé avec proposer_sujet. "
                            "Continue : cherche des actualités de moins de 7 jours et propose les meilleures. "
                            "Si tu n'en trouves vraiment aucune, explique pourquoi dans ton mot du matin.")


def lancer_nuit():
    """Fait travailler toute l'équipe. Renvoie le rapport, ou None si une équipe travaille déjà."""
    if not stockage.prendre_verrou():
        stockage.journal("Équipe déjà au travail : lancement ignoré.")
        return None
    try:
        stockage.journal("=== Début de la nuit ===")
        resultats = []
        for membre in MEMBRES:
            stockage.AGENT_COURANT = membre.nom
            avant = {p["id"] for p in stockage.toute_la_file()}
            stockage.journal(f"{membre.nom} commence.")
            resultat = {"nom": membre.nom, "metier": membre.metier}
            try:
                conversation = [{"role": "user", "content": "Commence ton travail de la nuit."}]
                for relance in range(RELANCES + 1):
                    mot, conversation = boucle(
                        membre.instructions(), conversation, fiches(membre.outils),
                        evenement=lambda nom, args, qui=membre.nom: stockage.journal(f"{qui} -> {nom} {args}"),
                        tours_max=membre.tours_max, patience=PATIENCE_NUIT, budget=BUDGET_NUIT)
                    a_propose = any(p["id"] not in avant for p in stockage.toute_la_file())
                    sans_mot = mot in ("C'est fait.", ECHEC)
                    if a_propose and not sans_mot:
                        break
                    # Un agent autonome vérifie que la mission est remplie avant de rendre la main.
                    # Personne n'est là pour le relancer : c'est le chef d'orchestre qui s'en charge.
                    stockage.journal(f"{membre.nom} a rendu la main trop tôt : relance n°{relance + 1}.")
                    conversation.append({"role": "user", "content": RELANCE_SANS_PROPOSITION if not a_propose
                                         else "Termine par ton mot du matin : 2 à 3 phrases sur la tendance de la nuit."})
                resultat["mot"] = mot if mot not in ("C'est fait.", ECHEC) else "Pas de mot du matin cette fois."
            except Exception as e:   # un membre en panne n'empêche pas les autres de travailler
                resultat["erreur"] = str(e)
                stockage.journal(f"{membre.nom} a échoué : {e}")
            resultat["propositions"] = [p for p in stockage.toute_la_file() if p["id"] not in avant]
            stockage.journal(f"{membre.nom} a fini : {len(resultat['propositions'])} proposition(s).")
            resultats.append(resultat)
        rapport = stockage.ecrire_rapport(resultats)
        stockage.journal("=== Fin de la nuit ===")
        return rapport
    finally:
        stockage.AGENT_COURANT = "?"
        stockage.liberer_verrou()
