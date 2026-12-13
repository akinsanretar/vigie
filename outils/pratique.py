"""Le quotidien : calculs justes, dates, minuteurs, ouvrir un site ou une application, presse-papiers.

Un modèle de langage prédit des mots : il peut se tromper sur 17,3 % de 2 480 € ou sur le jour
de la semaine du 14 juillet. Ce qui doit être exact se calcule ici, en Python.
"""
import ast
import math
import operator
import re
import subprocess
import sys
import threading
import webbrowser
from datetime import date, datetime, timedelta

from . import entier, nombre, outil, texte
from .bureau import ouvrir_chemin

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


# ---------- CALCULATRICE ----------
# On n'utilise surtout pas eval() : il exécuterait n'importe quel code Python.
# On lit l'expression comme un arbre et on n'accepte que des nombres et des opérations connues.
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
              ast.USub: operator.neg, ast.UAdd: operator.pos}
FONCTIONS_MATH = {"racine": math.sqrt, "sqrt": math.sqrt, "abs": abs, "round": round, "arrondi": round,
                  "min": min, "max": max, "log": math.log, "ln": math.log, "log10": math.log10, "exp": math.exp,
                  "sin": math.sin, "cos": math.cos, "tan": math.tan}
CONSTANTES = {"pi": math.pi, "e": math.e}


def _evaluer(noeud):
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, (int, float)):
        return noeud.value
    if isinstance(noeud, ast.Name) and noeud.id in CONSTANTES:
        return CONSTANTES[noeud.id]
    if isinstance(noeud, ast.UnaryOp) and type(noeud.op) in OPERATIONS:
        return OPERATIONS[type(noeud.op)](_evaluer(noeud.operand))
    if isinstance(noeud, ast.BinOp) and type(noeud.op) in OPERATIONS:
        gauche, droite = _evaluer(noeud.left), _evaluer(noeud.right)
        if isinstance(noeud.op, ast.Pow) and abs(droite) > 100:
            raise ValueError("Puissance trop grande")
        return OPERATIONS[type(noeud.op)](gauche, droite)
    if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) and noeud.func.id in FONCTIONS_MATH:
        return FONCTIONS_MATH[noeud.func.id](*[_evaluer(a) for a in noeud.args])
    raise ValueError("Expression non autorisée")


@outil("Calcule une expression mathématique de façon exacte. Utilise-le pour TOUT calcul "
       "(budget, pourcentage, conversion, intérêts), même simple.",
       expression=texte("L'expression avec des points pour les décimales, ex : 2480 * 17.3 / 100, "
                        "(1250 - 980) / 980 * 100, racine(144), 150 * 12 * 1.07 ** 5"))
def calculer(expression):
    propre = expression.replace("^", "**").replace("×", "*").replace("÷", "/").replace("%", "/100")
    resultat = _evaluer(ast.parse(propre, mode="eval").body)
    if isinstance(resultat, float) and resultat.is_integer():
        resultat = int(resultat)
    elif isinstance(resultat, float):
        resultat = round(resultat, 6)
    return {"expression": expression, "resultat": resultat}


# ---------- DATES ----------
def _lire_date(texte_date):
    for format_ in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m"):
        try:
            d = datetime.strptime(texte_date.strip(), format_).date()
            return d.replace(year=date.today().year) if format_ == "%d/%m" else d
        except ValueError:
            pass
    raise ValueError("Date illisible : utilise le format JJ/MM/AAAA")


@outil("Renseigne sur une date : jour de la semaine, nombre de jours d'écart avec aujourd'hui, "
       "numéro de semaine. Peut aussi ajouter ou retirer des jours (« dans 3 semaines », « il y a 10 jours »).",
       date_cible=texte("Facultatif. Date au format JJ/MM/AAAA. Vide = aujourd'hui.", facultatif=True),
       ajouter_jours=entier("Facultatif. Jours à ajouter (négatif pour reculer), ex : 21.", facultatif=True))
def calendrier(date_cible="", ajouter_jours=0):
    d = _lire_date(date_cible) if date_cible else date.today()
    d += timedelta(days=int(ajouter_jours))
    ecart = (d - date.today()).days
    return {"date": f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}",
            "jours_depuis_aujourd_hui": ecart, "semaine_numero": d.isocalendar()[1]}


# ---------- MINUTEURS ET RAPPELS ----------
# L'application remplace cette fonction par la sienne (afficher + dire le rappel à voix haute).
annoncer = print
MINUTEURS = []


@outil("Lance un minuteur ou un rappel : à l'heure dite, Vigie prévient l'utilisateur à voix haute. "
       "Pour une heure précise (« à 18 h »), calcule d'abord le nombre de minutes qui restent. "
       "Le rappel ne fonctionne que si Vigie reste ouverte.",
       minutes=nombre("Dans combien de minutes, ex : 10 ou 0.5"),
       message=texte("Ce qu'il faudra lui rappeler, ex : sortir les pâtes"))
def minuteur(minutes, message):
    minutes = float(minutes)
    if not 0 < minutes <= 24 * 60:
        return {"erreur": "Un minuteur dure entre quelques secondes et 24 heures."}
    fin = datetime.now() + timedelta(minutes=minutes)

    def sonner():
        MINUTEURS.remove(entree)
        annoncer(f"Rappel : {message}")

    entree = {"message": message, "fin": fin.strftime("%H:%M:%S"), "minuteur": threading.Timer(minutes * 60, sonner)}
    entree["minuteur"].daemon = True
    entree["minuteur"].start()
    MINUTEURS.append(entree)
    return {"ok": True, "sonnera_a": fin.strftime("%H:%M"), "message": message}


@outil("Liste les minuteurs en cours, ou en annule un.",
       annuler=texte("Facultatif. Un mot du minuteur à annuler, ex : pâtes. Vide = juste lister.", facultatif=True))
def minuteurs(annuler=""):
    if annuler:
        for m in [m for m in MINUTEURS if annuler.lower() in m["message"].lower()]:
            m["minuteur"].cancel()
            MINUTEURS.remove(m)
    return {"en_cours": [{"message": m["message"], "fin": m["fin"]} for m in MINUTEURS]}


# ---------- OUVRIR UN SITE OU UNE APPLICATION ----------
# Liste blanche : Vigie ne peut lancer QUE ces applications. Jamais une commande libre,
# sinon un texte piégé lu sur le web pourrait lui faire exécuter n'importe quoi.
APPLICATIONS = {
    "calculatrice": "calc", "bloc-notes": "notepad", "explorateur": "explorer", "paint": "mspaint",
    "paramètres": "ms-settings:", "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "outlook": "outlook", "teams": "msteams:", "spotify": "spotify:", "horloge": "ms-clock:",
}
SITES = {
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "yahoo mail": "https://mail.yahoo.com", "outlook web": "https://outlook.live.com",
    "linkedin": "https://www.linkedin.com", "github": "https://github.com/akinsanretar/vigie",
    "google": "https://www.google.com", "google agenda": "https://calendar.google.com",
    "trade republic": "https://app.traderepublic.com", "ouigo": "https://www.ouigo.com",
    "netflix": "https://www.netflix.com", "deezer": "https://www.deezer.com", "maps": "https://www.google.com/maps",
}


@outil("Ouvre un site web ou une application de l'ordinateur. Applications possibles : "
       + ", ".join(APPLICATIONS) + ". Sites connus : " + ", ".join(SITES) + ". "
       "Accepte aussi une adresse web complète (https://...), par exemple une recherche Google ou YouTube.",
       cible=texte("Nom de l'application ou du site, ou adresse https://"))
def ouvrir(cible):
    nom = cible.strip().lower()
    if nom in APPLICATIONS:
        if sys.platform != "win32":
            return {"erreur": "Les applications ne s'ouvrent que sous Windows."}
        ouvrir_chemin(APPLICATIONS[nom])
        return {"ok": True, "ouvert": cible}
    adresse = SITES.get(nom) or cible.strip()
    if re.match(r"^[\w-]+(\.[\w-]+)+(/.*)?$", adresse):     # « leboncoin.fr » -> https://leboncoin.fr
        adresse = "https://" + adresse
    if not adresse.startswith(("https://", "http://")):
        return {"erreur": f"Je ne connais pas « {cible} ». Donne-moi son adresse web ou ajoute-la à la liste."}
    webbrowser.open(adresse)
    return {"ok": True, "ouvert": adresse}


# ---------- PRESSE-PAPIERS ----------
@outil("Copie un texte dans le presse-papiers : l'utilisateur n'a plus qu'à le coller (Ctrl + V). "
       "Idéal pour un mail, un message ou un post que tu viens de rédiger.",
       contenu=texte("Le texte exact à copier"))
def copier(contenu):
    if sys.platform != "win32":
        return {"erreur": "Le presse-papiers n'est géré que sous Windows."}
    # « clip » est l'outil de Windows ; le BOM UTF-16 lui fait comprendre les accents.
    subprocess.run("clip", input=("﻿" + contenu).encode("utf-16-le"), check=True)
    return {"ok": True, "caracteres": len(contenu)}
