"""Vigie, l'application de bureau.

Lancer :  python app_bureau.py   (ou double-clic sur Vigie.bat)
Pour lui parler :
  - dis « Dis Vigie », puis ta question (elle comprend seule quand tu as fini) ;
  - ou Ctrl + Espace depuis n'importe quelle application ;
  - pour lui couper la parole pendant qu'elle répond : dis « Vigie ».

Le cerveau ne change pas : on réutilise agent() de vigie.py. Ce fichier relie
la fenêtre (interface/index.html) à l'oreille, au cerveau et à la voix.
"""
import json
import os
import threading
import time
import webbrowser
from datetime import datetime

import keyboard   # raccourci clavier global, actif même quand Vigie est cachée
import webview    # affiche la page HTML dans une vraie fenêtre Windows

import voix
from equipe import stockage, synchro
from outils import equipe as outils_equipe
from outils import pratique
from outils.memoire import echanges, enregistrer_memoire, sauver_historique
from vigie import (DOSSIER, GROQ_KEY, agent, charger_historique, charger_memoire,
                   nouvelle_conversation)

RACCOURCI = "ctrl+space"
LARGEUR, HAUTEUR = 400, 720
MODELE_REVEIL = os.path.join(DOSSIER, "modeles", "vosk-model-small-fr-0.22")

# Comment présenter chaque main dans une pastille de l'interface
PASTILLES = {
    "obtenir_meteo": lambda a: ("Météo", a.get("ville", "")),
    "obtenir_cours": lambda a: ("Bourse", a.get("symbole", "")),
    "lire_veille": lambda a: ("Veille", a.get("mots_cles") or "dernières actus"),
    "rechercher_web": lambda a: ("Web", a.get("requete", "")),
    "lire_page": lambda a: ("Lecture", a.get("url", "")),
    "se_souvenir": lambda a: ("Mémoire", "nouveau souvenir"),
    "oublier_fait": lambda a: ("Mémoire", "oubli : " + a.get("recherche", "")),
    "prendre_note": lambda a: ("Note", a.get("carnet") or "Notes rapides"),
    "lire_notes": lambda a: ("Notes", a.get("recherche") or a.get("carnet") or "relecture"),
    "creer_presentation": lambda a: ("Diapos", a.get("titre", "")),
    "creer_document": lambda a: ("Word", a.get("titre", "")),
    "lister_fichiers": lambda a: ("Fichiers", "liste"),
    "lire_fichier": lambda a: ("Fichiers", a.get("nom", "")),
    "ouvrir_fichier": lambda a: ("Ouvrir", a.get("nom", "")),
    "calculer": lambda a: ("Calcul", a.get("expression", "")),
    "calendrier": lambda a: ("Calendrier", a.get("date_cible") or "aujourd'hui"),
    "minuteur": lambda a: ("Minuteur", f"{a.get('minutes', '')} min · {a.get('message', '')}"),
    "minuteurs": lambda a: ("Minuteurs", a.get("annuler") or "en cours"),
    "ouvrir": lambda a: ("Ouvrir", a.get("cible", "")),
    "copier": lambda a: ("Presse-papiers", "texte copié"),
    "retrouver_conversation": lambda a: ("Historique", a.get("recherche", "")),
    "rapport_de_la_nuit": lambda a: ("Équipe", "point du matin"),
    "decider": lambda a: ("Équipe", f"n°{a.get('numero', '')} : {a.get('decision', '')}"),
    "lancer_equipe": lambda a: ("Équipe", "au travail"),
    "proposer_sujet": lambda a: ("Iris", a.get("titre", "")),
}


class Pont:
    """Tout ce que l'interface peut demander à Python (window.pywebview.api.*)."""

    def __init__(self):
        self._historique = charger_historique()   # le fil des conversations, gardé sur le disque
        self._voix_active = True
        self._micro_actif = True
        self._occupe = False
        self._interrompu = False
        self._oreille = None

    # ----- Démarrage -----
    def _demarrer(self, *_):
        """Appelé quand la fenêtre est prête : on réaffiche le fil, puis on ouvre l'oreille."""
        self._maj_file()
        self._rattraper_la_nuit()
        fil = echanges(self._historique, depuis_separation=True)[-30:]
        if fil:
            self._js(f"vigie.historique({json.dumps(fil)})")
        try:
            self._oreille = voix.Oreille(MODELE_REVEIL, self._reveil, self._question, self._interruption)
        except Exception as e:
            return self._js(f"vigie.erreur({json.dumps('Micro indisponible : ' + str(e))})")
        self._veille()
        if not self._oreille.reveil_disponible:
            self._js('vigie.repondre("« Dis Vigie » n’est pas encore installé : lance installer_modele.py. '
                     'En attendant, utilise Ctrl + Espace.")')
        threading.Thread(target=self._suivre_niveau, daemon=True).start()
        pratique.annoncer = self._annonce   # les minuteurs parlent à travers l'application

    # ----- Python -> interface -----
    def _js(self, code):
        try:
            fenetre.evaluate_js(code)
        except Exception:
            pass   # fenêtre en cours de fermeture : rien de grave

    def _etat(self, nom, libelle=None):
        self._js(f"vigie.etat({json.dumps(nom)}, {json.dumps(libelle)})")

    def _mode(self, mode):
        if self._oreille:
            self._oreille.changer_mode(mode)

    def _veille(self):
        """Retour au repos : à l'écoute du mot d'activation, ou micro coupé."""
        if not self._micro_actif:
            self._mode("coupe")
            return self._etat("coupe")
        self._mode("veille")
        ecoute_nom = self._oreille and self._oreille.reveil_disponible
        self._etat("veille", "À l’écoute de « Dis Vigie »" if ecoute_nom else "En veille")

    def _pastille(self, nom, args):
        titre, detail = PASTILLES.get(nom, lambda a: (nom, ""))(args)
        self._js(f"vigie.outil({json.dumps(titre)}, {json.dumps(str(detail))})")

    def _suivre_niveau(self):
        """Envoie le volume du micro à l'interface pour animer le radar pendant que tu parles."""
        while True:
            if self._oreille and self._oreille.mode == "question":
                self._js(f"vigie.niveau({self._oreille.niveau:.2f})")
            time.sleep(0.08)

    # ----- L'équipe -----
    def _maj_file(self):
        self._js(f"vigie.file({json.dumps(stockage.en_attente())}, {json.dumps(stockage.equipe_au_travail())})")

    def _rattraper_la_nuit(self):
        """Mode cloud : on récupère le travail de la nuit sur GitHub.
        Mode PC : si le PC était éteint pendant la nuit, l'équipe travaille maintenant (après 6 h)."""
        if synchro.est_relie():
            synchro.synchroniser_en_fond(apres=lambda _: self._maj_file())
            return
        if datetime.now().hour >= 6 and not stockage.rapport_du_jour() and not stockage.equipe_au_travail():
            threading.Thread(target=outils_equipe.travailler_puis_prevenir, daemon=True).start()
            time.sleep(0.3)
            self._maj_file()

    def trancher(self, numero, oui):
        """Boutons Oui / Non du tiroir de l'équipe."""
        stockage.decider(int(numero), bool(oui))
        synchro.synchroniser_en_fond()
        return {"liste": stockage.en_attente(), "au_travail": stockage.equipe_au_travail()}

    def ouvrir_lien(self, url):
        """Ouvre l'article dans ton navigateur (et surtout pas dans la fenêtre de Vigie)."""
        if isinstance(url, str) and url.startswith(("https://", "http://")):
            webbrowser.open(url)

    def _annonce(self, message):
        """Un minuteur sonne ou l'équipe a fini : Vigie l'affiche et le dit, sauf si elle répond déjà."""
        self._maj_file()
        self._js(f"vigie.repondre({json.dumps(message)})")
        voix.bip()
        if not self._voix_active or self._occupe:
            return
        self._occupe = True
        try:
            self._mode("parole" if self._micro_actif else "coupe")
            self._etat("parole")
            voix.parler(message)
            self._veille()
        finally:
            self._occupe = False

    # ----- Ce que l'oreille signale -----
    def _reveil(self):
        voix.bip()
        self._js("vigie.effacer()")
        self._etat("ecoute")

    def _interruption(self):
        """Tu as dit « Vigie » pendant qu'elle parlait : elle se tait et t'écoute."""
        self._interrompu = True
        voix.arreter_parole()
        voix.bip()
        self._js("vigie.effacer()")
        self._etat("ecoute")

    def _question(self, morceaux):
        threading.Thread(target=self._traiter_question, args=(morceaux,), daemon=True).start()

    def _traiter_question(self, morceaux):
        if not morceaux:
            self._js('vigie.repondre("Je n’ai rien entendu.")')
            return self._veille()
        self._etat("reflexion")
        try:
            texte = voix.transcrire(morceaux, GROQ_KEY)
        except Exception as e:
            self._js(f"vigie.erreur({json.dumps('Je n’ai pas pu t’entendre : ' + str(e))})")
            return self._veille()
        if not texte:
            self._js('vigie.repondre("Je n’ai rien entendu.")')
            return self._veille()
        self._js(f"vigie.entendu({json.dumps(texte)})")
        self._repondre(texte)

    # ----- Interface -> Python -----
    def parler(self):
        """Bouton « Parler » ou Ctrl + Espace : selon le moment, commencer, finir ou interrompre."""
        if not self._oreille:
            return
        mode = self._oreille.mode
        if mode == "question":
            self._oreille.terminer_question()
        elif mode == "parole":
            self._oreille.changer_mode("question")
            self._interruption()
        elif not self._occupe:
            self._oreille.changer_mode("question")
            self._reveil()

    def ecrire(self, texte):
        self._js("vigie.effacer()")
        self._js(f"vigie.entendu({json.dumps(texte)})")
        threading.Thread(target=self._repondre, args=(texte,), daemon=True).start()

    def briefing(self):
        self.ecrire("Fais-moi mon briefing.")

    def _repondre(self, question):
        for _ in range(60):            # si une réponse interrompue se termine encore, on l'attend un instant
            if not self._occupe:
                break
            time.sleep(0.05)
        self._occupe = True
        self._mode("attente")
        self._etat("reflexion")
        try:
            reponse, self._historique = agent(question, self._historique, evenement=self._pastille)
            self._js(f"vigie.repondre({json.dumps(reponse)})")
            if self._voix_active:
                self._interrompu = False
                self._mode("parole" if self._micro_actif else "coupe")
                self._etat("parole")
                voix.parler(reponse)
                if self._interrompu:
                    # On le dit au cerveau : tu n'as pas entendu la fin de sa réponse
                    self._historique[-1]["content"] += "\n[Réponse interrompue par l'utilisateur avant la fin.]"
                    sauver_historique(self._historique)
                    return
            self._veille()
        except Exception as e:
            self._js(f"vigie.erreur({json.dumps('Problème : ' + str(e))})")
            self._veille()
        finally:
            self._occupe = False
            self._maj_file()   # une décision prise à la voix met à jour le bouton de l'équipe

    def nouvelle_conversation(self):
        """Bouton « Nouvelle conversation » : page blanche pour le cerveau, l'ancien fil reste archivé."""
        if self._occupe:
            return False
        self._historique = nouvelle_conversation(self._historique)
        return True

    def souvenirs(self):
        return charger_memoire()

    def oublier(self, index):
        memoire = charger_memoire()
        if 0 <= index < len(memoire):
            memoire.pop(index)
            enregistrer_memoire(memoire)
        return memoire

    def regler_voix(self, active):
        self._voix_active = bool(active)
        if not active:
            voix.arreter_parole()

    def regler_micro(self, actif):
        """Couper le micro : plus rien n'est écouté, même pas « Dis Vigie »."""
        self._micro_actif = bool(actif)
        if not self._occupe:
            self._veille()

    def reduire(self):
        fenetre.minimize()

    def fermer(self):
        voix.arreter_parole()
        fenetre.destroy()


def raccourci_global():
    """Ctrl + Espace, depuis n'importe où : Vigie réapparaît et écoute."""
    fenetre.restore()
    fenetre.show()
    pont.parler()


if __name__ == "__main__":
    pont = Pont()
    ecran = webview.screens[0]
    fenetre = webview.create_window(
        "Vigie",
        url=os.path.join(DOSSIER, "interface", "index.html"),
        js_api=pont,
        width=LARGEUR, height=HAUTEUR,
        x=ecran.width - LARGEUR - 24, y=ecran.height - HAUTEUR - 64,   # en bas à droite
        frameless=True, easy_drag=False, transparent=True, on_top=True,
    )
    fenetre.events.loaded += pont._demarrer
    keyboard.add_hotkey(RACCOURCI, raccourci_global)
    webview.start()
