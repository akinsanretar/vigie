"""Vigie, l'application de bureau.

Lancer :  python app_bureau.py   (ou double-clic sur Vigie.bat)
Ctrl + Espace, depuis n'importe quelle application : parler à Vigie (rappuie pour terminer).

Le cerveau ne change pas : on réutilise agent() de vigie.py. Ce fichier ne fait que relier
la fenêtre (interface/index.html) aux oreilles, au cerveau et à la voix.
"""
import json
import os
import threading
import time

import keyboard   # raccourci clavier global, actif même quand Vigie est cachée
import webview    # affiche la page HTML dans une vraie fenêtre Windows

import voix
from vigie import DOSSIER, FICHIER_MEMOIRE, GROQ_KEY, agent, charger_memoire

RACCOURCI = "ctrl+space"
LARGEUR, HAUTEUR = 400, 720

# Comment présenter chaque main dans une pastille de l'interface
PASTILLES = {
    "obtenir_meteo": lambda a: ("Météo", a.get("ville", "")),
    "obtenir_cours": lambda a: ("Bourse", a.get("symbole", "")),
    "lire_veille": lambda a: ("Veille", a.get("mots_cles") or "dernières actus"),
    "se_souvenir": lambda a: ("Mémoire", "nouveau souvenir"),
}


class Pont:
    """Tout ce que l'interface peut demander à Python (window.pywebview.api.*)."""

    def __init__(self):
        self._historique = []     # la mémoire courte de la conversation
        self._voix_active = True
        self._enregistreur = None
        self._occupe = False

    # ----- Python -> interface -----
    def _js(self, code):
        try:
            fenetre.evaluate_js(code)
        except Exception:
            pass   # fenêtre en cours de fermeture : rien de grave

    def _etat(self, nom):
        self._js(f"vigie.etat({json.dumps(nom)})")

    def _pastille(self, nom, args):
        titre, detail = PASTILLES.get(nom, lambda a: (nom, ""))(args)
        self._js(f"vigie.outil({json.dumps(titre)}, {json.dumps(str(detail))})")

    # ----- Interface -> Python -----
    def parler(self):
        """Un appui : Vigie écoute. Deuxième appui : elle arrête d'écouter et répond."""
        if self._enregistreur:
            rec, self._enregistreur = self._enregistreur, None
            threading.Thread(target=self._traiter_voix, args=(rec,), daemon=True).start()
        elif not self._occupe:
            voix.arreter_parole()                      # on peut couper Vigie pour lui reparler
            self._enregistreur = voix.Enregistreur()
            self._enregistreur.demarrer()
            self._js("vigie.effacer()")
            self._etat("ecoute")
            threading.Thread(target=self._suivre_niveau, daemon=True).start()

    def _suivre_niveau(self):
        """Envoie le volume du micro à l'interface pour animer le radar."""
        while self._enregistreur:
            self._js(f"vigie.niveau({self._enregistreur.niveau:.2f})")
            time.sleep(0.08)

    def _traiter_voix(self, rec):
        self._etat("reflexion")
        try:
            texte = rec.arreter_et_transcrire(GROQ_KEY)
        except Exception as e:
            return self._js(f"vigie.erreur({json.dumps('Je n’ai pas pu t’entendre : ' + str(e))})")
        if not texte:
            self._js('vigie.repondre("Je n’ai rien entendu.")')
            return self._etat("veille")
        self._js(f"vigie.entendu({json.dumps(texte)})")
        self._repondre(texte)

    def ecrire(self, texte):
        self._js("vigie.effacer()")
        self._js(f"vigie.entendu({json.dumps(texte)})")
        threading.Thread(target=self._repondre, args=(texte,), daemon=True).start()

    def briefing(self):
        self.ecrire("Fais-moi mon briefing.")

    def _repondre(self, question):
        if self._occupe:
            return
        self._occupe = True
        self._etat("reflexion")
        try:
            reponse, self._historique = agent(question, self._historique, evenement=self._pastille)
            self._js(f"vigie.repondre({json.dumps(reponse)})")
            if self._voix_active:
                self._etat("parole")
                voix.parler(reponse)
            self._etat("veille")
        except Exception as e:
            self._js(f"vigie.erreur({json.dumps('Problème : ' + str(e))})")
        finally:
            self._occupe = False

    def souvenirs(self):
        return charger_memoire()

    def oublier(self, index):
        memoire = charger_memoire()
        if 0 <= index < len(memoire):
            memoire.pop(index)
            with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
                json.dump(memoire, f, ensure_ascii=False, indent=1)
        return memoire

    def regler_voix(self, active):
        self._voix_active = bool(active)
        if not active:
            voix.arreter_parole()

    def reduire(self):
        fenetre.minimize()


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
    keyboard.add_hotkey(RACCOURCI, raccourci_global)
    webview.start()
