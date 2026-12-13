"""Synchroniser l'équipe entre ton PC et le cloud.

Quand l'équipe travaille sur GitHub, ses données vivent dans ton dépôt PRIVÉ « vigie-nuit ».
Le dossier Documents\\Espace Vigie\\Équipe de ton PC en est une copie (un « clone » git).

    la nuit   : GitHub lance Iris, qui dépose ses propositions dans le dépôt privé
    le matin  : Vigie récupère ces propositions sur ton PC
    tu décides: Vigie renvoie tes oui / non au dépôt, pour qu'Iris apprenne tes goûts

Le seul fichier modifié des deux côtés est la file de validation. Plutôt que de laisser git
« mélanger » deux versions d'un fichier JSON (et de casser sa structure), on fusionne nous-mêmes,
proposition par proposition : les nouveautés du cloud + tes décisions prises sur le PC.
"""
import json
import os
import subprocess
import sys
import threading
from datetime import datetime

from . import stockage

_un_a_la_fois = threading.Lock()
SANS_FENETRE = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def est_relie():
    """Vrai si le dossier de l'équipe est relié à un dépôt GitHub (mode cloud)."""
    return (stockage.DOSSIER / ".git").exists()


def _git(*args, timeout=60):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}   # jamais de question bloquante en arrière-plan
    return subprocess.run(["git", *args], cwd=stockage.DOSSIER, capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout, env=env, creationflags=SANS_FENETRE)


def _cle(p):
    return p.get("lien") or f"{p.get('agent')}|{p.get('titre')}"


def _date(p):
    try:
        return datetime.strptime(p.get("cree", ""), stockage.FORMAT)
    except ValueError:
        return datetime.min


def fusionner(locale, distante):
    """Le cloud apporte les nouvelles propositions ; le PC apporte tes décisions."""
    resultat = [dict(p) for p in distante]
    index = {_cle(p): p for p in resultat}
    numeros = {p["id"] for p in resultat}
    for p in locale:
        commune = index.get(_cle(p))
        if commune:
            if commune["statut"] == "en_attente" and p["statut"] in ("retenu", "ecarte"):
                commune["statut"], commune["decide"] = p["statut"], p.get("decide", "")
        else:   # proposition qui n'existe que sur le PC (créée avant de passer au cloud)
            p = dict(p)
            if p["id"] in numeros:
                p["id"] = max(numeros) + 1   # deux propositions ne doivent jamais partager un numéro
            numeros.add(p["id"])
            resultat.append(p)
            index[_cle(p)] = p
    return sorted(resultat, key=_date)


def adresse_web():
    """L'adresse GitHub du dépôt privé, pour l'ouvrir dans le navigateur."""
    r = _git("remote", "get-url", "origin", timeout=10)
    url = r.stdout.strip().removesuffix(".git")
    return url if url.startswith("https://") else ""


def synchroniser():
    """Récupère le travail du cloud et envoie tes décisions. Sans Internet : on réessaiera plus tard."""
    if not est_relie():
        return {"relie": False}
    with _un_a_la_fois:
        locale = stockage._lire(stockage.FICHIER_FILE, [])
        try:
            r = _git("fetch", "origin")
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"ok": False, "erreur": f"git indisponible : {e}"}
        if r.returncode:
            return {"ok": False, "erreur": "pas de connexion à GitHub, on réessaiera plus tard"}
        branche = _git("symbolic-ref", "--short", "refs/remotes/origin/HEAD").stdout.strip() or "origin/main"
        texte = _git("show", f"{branche}:{stockage.FICHIER_FILE.name}")
        distante = json.loads(texte.stdout) if texte.returncode == 0 and texte.stdout.strip() else []
        avant = {_cle(p) for p in locale}
        fusion = fusionner(locale, distante)
        # On aligne le dossier sur le cloud (nouveaux rapports, journal), puis on réécrit la file fusionnée.
        _git("reset", "--hard", branche)
        nouvelles = [p for p in fusion if _cle(p) not in avant and p["statut"] == "en_attente"]
        if fusion != distante:
            stockage._ecrire(stockage.FICHIER_FILE, fusion)
            _git("add", stockage.FICHIER_FILE.name)
            # Signature fixe : pas besoin que git soit configuré avec ton nom sur ce PC
            _git("-c", "user.name=Vigie (PC)", "-c", "user.email=vigie@users.noreply.github.com",
                 "commit", "-m", f"Décisions du {datetime.now().strftime(stockage.FORMAT)}")
            envoi = _git("push", "origin", f"HEAD:{branche.split('/', 1)[1]}")
            if envoi.returncode:
                # Pas grave : tes décisions restent dans le fichier et repartiront à la prochaine synchro.
                return {"ok": False, "erreur": "décisions gardées sur le PC, envoi au prochain essai",
                        "nouvelles": len(nouvelles)}
        return {"ok": True, "nouvelles": len(nouvelles)}


def synchroniser_en_fond(apres=None):
    def tache():
        resultat = synchroniser()
        if apres:
            apres(resultat)
    threading.Thread(target=tache, daemon=True).start()
