"""La mémoire de l'équipe : file de validation, rapports de nuit, journal, verrou.

Tout est rangé dans Documents\\Espace Vigie\\Équipe, en dehors du code (donc jamais publié).
Dans le cloud, GitHub indique un autre dossier grâce à la variable d'environnement VIGIE_EQUIPE.
"""
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

from config import ESPACE

DOSSIER = Path(os.getenv("VIGIE_EQUIPE") or ESPACE / "Équipe")
FICHIER_FILE = DOSSIER / "file_validation.json"
FICHIER_RAPPORT = DOSSIER / "dernier_rapport.json"
FICHIER_JOURNAL = DOSSIER / "journal.log"
FICHIER_VERROU = DOSSIER / ".verrou"
DOSSIER_RAPPORTS = DOSSIER / "Rapports"
CARNET_RETENUS = "Newsletter - sujets retenus"
EXPIRATION_JOURS = 7          # une proposition sans réponse depuis 7 jours disparaît de la file

AGENT_COURANT = "?"           # qui est en train de travailler (renseigné par le chef d'orchestre)
FORMAT = "%d/%m/%Y %H:%M"


def _lire(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return defaut


def _ecrire(chemin, donnees):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    temporaire = str(chemin) + ".tmp"
    with open(temporaire, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    os.replace(temporaire, chemin)   # écriture en deux temps : jamais de fichier à moitié écrit


# ---------- LE JOURNAL ----------
# La nuit, personne ne regarde l'écran. Le journal est la seule trace de ce qui s'est passé.
def journal(message):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if FICHIER_JOURNAL.exists() and FICHIER_JOURNAL.stat().st_size > 300_000:   # on garde les entrées récentes
        lignes = FICHIER_JOURNAL.read_text(encoding="utf-8").splitlines(keepends=True)
        FICHIER_JOURNAL.write_text("".join(lignes[len(lignes) // 2:]), encoding="utf-8")
    with open(FICHIER_JOURNAL, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().strftime('%d/%m/%Y %H:%M:%S')}  {message}\n")


# ---------- LE VERROU ----------
# Si la tâche de nuit et l'application se lancent en même temps, une seule équipe doit travailler.
def prendre_verrou(duree_max_min=45):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if FICHIER_VERROU.exists() and time.time() - FICHIER_VERROU.stat().st_mtime < duree_max_min * 60:
        return False
    FICHIER_VERROU.write_text(datetime.now().strftime(FORMAT), encoding="utf-8")
    return True


def liberer_verrou():
    FICHIER_VERROU.unlink(missing_ok=True)


def equipe_au_travail():
    return FICHIER_VERROU.exists() and time.time() - FICHIER_VERROU.stat().st_mtime < 45 * 60


# ---------- LA FILE DE VALIDATION ----------
def toute_la_file():
    file = _lire(FICHIER_FILE, [])
    limite = datetime.now() - timedelta(days=EXPIRATION_JOURS)
    for p in file:
        if p["statut"] == "en_attente" and datetime.strptime(p["cree"], FORMAT) < limite:
            p["statut"] = "expire"
    return file


def en_attente():
    return [p for p in toute_la_file() if p["statut"] == "en_attente"]


def ajouter_proposition(**contenu):
    file = toute_la_file()
    if contenu.get("lien") and any(p.get("lien") == contenu["lien"] for p in file):
        return None   # déjà proposé une autre nuit : on ne le repropose pas
    numero = max((p["id"] for p in file), default=0) + 1
    proposition = {"id": numero, "agent": AGENT_COURANT, "cree": datetime.now().strftime(FORMAT),
                   "statut": "en_attente", **contenu}
    file.append(proposition)
    _ecrire(FICHIER_FILE, file[-300:])
    return proposition


def decider(numero, oui):
    """Applique ta décision. C'est la seule porte de sortie d'une proposition."""
    from outils.bureau import prendre_note   # import ici pour éviter une boucle d'imports
    file = toute_la_file()
    for p in file:
        if p["id"] == numero and p["statut"] == "en_attente":
            p["statut"] = "retenu" if oui else "ecarte"
            p["decide"] = datetime.now().strftime(FORMAT)
            if oui:
                prendre_note(f"{p['titre']} — {p['resume']} (Source : {p.get('source', '')}, {p.get('lien', '')})",
                             CARNET_RETENUS)
            _ecrire(FICHIER_FILE, file)
            return p
    return None


def decisions_recentes(n=12):
    """Ce que tu as retenu ou écarté récemment : l'équipe s'en sert pour apprendre tes goûts."""
    decides = [p for p in toute_la_file() if p["statut"] in ("retenu", "ecarte")]
    return decides[-n:]


def liens_deja_proposes():
    return [p["lien"] for p in toute_la_file() if p.get("lien")][-60:]


# ---------- LES RAPPORTS ----------
def ecrire_rapport(resultats):
    maintenant = datetime.now()
    rapport = {"date": maintenant.strftime(FORMAT), "jour": maintenant.strftime("%Y-%m-%d"), "membres": resultats}
    _ecrire(FICHIER_RAPPORT, rapport)
    # Une version lisible, à ouvrir dans le Bloc-notes si tu veux tout relire
    DOSSIER_RAPPORTS.mkdir(parents=True, exist_ok=True)
    lignes = [f"# Rapport de l'équipe, {rapport['date']}", ""]
    for m in resultats:
        lignes.append(f"## {m['nom']} ({m['metier']})")
        lignes.append(m.get("mot") or f"Erreur : {m.get('erreur')}")
        for p in m.get("propositions", []):
            lignes.append(f"- [{p['id']}] {p['titre']} : {p['resume']} ({p.get('source', '')}, {p.get('lien', '')})")
        lignes.append("")
    (DOSSIER_RAPPORTS / f"{rapport['jour']}.md").write_text("\n".join(lignes), encoding="utf-8")
    return rapport


def dernier_rapport():
    return _lire(FICHIER_RAPPORT, None)


def rapport_du_jour():
    r = dernier_rapport()
    return bool(r) and r.get("jour") == datetime.now().strftime("%Y-%m-%d")
