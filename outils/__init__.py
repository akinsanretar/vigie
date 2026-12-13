"""Le registre des outils de Vigie (ses « mains »).

Avant, chaque outil était écrit à trois endroits : la fonction, sa fiche, et le standard
qui relie les deux. Avec 20 outils, on finit forcément par en oublier un.

Ici, chaque outil se déclare lui-même avec le décorateur @outil, juste au-dessus de sa fonction :

    @outil("Donne la météo d'une ville.", ville=texte("Nom de la ville"))
    def obtenir_meteo(ville): ...

Le décorateur range la fiche dans OUTILS (ce que lit le cerveau) et la fonction dans
FONCTIONS (ce qu'exécute Python). Ajouter une compétence = écrire UNE fonction.
"""
import json

OUTILS = []      # les fiches, envoyées au cerveau
FONCTIONS = {}   # nom -> vraie fonction Python


# ---------- Petits raccourcis pour décrire les paramètres ----------
def texte(description, facultatif=False):
    return {"type": "string", "description": description, "_facultatif": facultatif}


def entier(description, facultatif=False):
    return {"type": "integer", "description": description, "_facultatif": facultatif}


def nombre(description, facultatif=False):
    return {"type": "number", "description": description, "_facultatif": facultatif}


def liste(description, elements, facultatif=False):
    return {"type": "array", "description": description, "items": elements, "_facultatif": facultatif}


def outil(description, **parametres):
    """Décorateur : inscrit la fonction dans le registre, avec sa fiche."""
    def inscrire(fonction):
        proprietes, obligatoires = {}, []
        for nom, schema in parametres.items():
            schema = dict(schema)
            if not schema.pop("_facultatif"):
                obligatoires.append(nom)
            proprietes[nom] = schema
        OUTILS.append({"type": "function", "function": {
            "name": fonction.__name__,
            "description": description,
            "parameters": {"type": "object", "properties": proprietes, "required": obligatoires},
        }})
        FONCTIONS[fonction.__name__] = fonction
        return fonction
    return inscrire


TAILLE_MAX = 8000   # un résultat trop long ralentit le cerveau et coûte cher : on le coupe


def lire_arguments(arguments_json):
    """Le cerveau envoie ses arguments en JSON. S'ils sont illisibles, on renvoie None."""
    try:
        args = json.loads(arguments_json or "{}")
        return args if isinstance(args, dict) else None
    except json.JSONDecodeError:
        return None


def executer(nom, args):
    """Exécute l'outil demandé par le cerveau. Ne lève jamais d'erreur : la renvoie au cerveau."""
    if args is None:
        return {"erreur": "Arguments illisibles : renvoie-les en JSON valide."}
    if nom not in FONCTIONS:
        return {"erreur": f"Outil inconnu : {nom}"}
    try:
        return FONCTIONS[nom](**args)
    except TypeError as e:          # le cerveau a mal nommé un paramètre
        return {"erreur": f"Paramètres incorrects pour {nom} : {e}"}
    except Exception as e:          # une main qui échoue ne fait pas tomber tout l'agent
        return {"erreur": f"L'outil {nom} a échoué : {e}"}


def en_texte(resultat):
    contenu = json.dumps(resultat, ensure_ascii=False)
    if len(contenu) > TAILLE_MAX:
        contenu = contenu[:TAILLE_MAX] + " …[résultat tronqué]"
    return contenu


# Chaque module ajoute ses outils au registre au moment de son import.
from . import infos, memoire, bureau, pratique  # noqa: E402,F401
