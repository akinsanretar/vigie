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
PRIVES = set()   # outils réservés à un spécialiste de l'équipe : Vigie ne les voit pas


# ---------- Petits raccourcis pour décrire les paramètres ----------
def texte(description, facultatif=False):
    return {"type": "string", "description": description, "_facultatif": facultatif}


def entier(description, facultatif=False):
    return {"type": "integer", "description": description, "_facultatif": facultatif}


def nombre(description, facultatif=False):
    return {"type": "number", "description": description, "_facultatif": facultatif}


def liste(description, elements, facultatif=False):
    return {"type": "array", "description": description, "items": elements, "_facultatif": facultatif}


def outil(description, prive=False, **parametres):
    """Décorateur : inscrit la fonction dans le registre, avec sa fiche.
    prive=True : outil réservé à un spécialiste (Vigie ne le reçoit pas)."""
    def inscrire(fonction):
        if prive:
            PRIVES.add(fonction.__name__)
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


def fiches(noms=None):
    """Les fiches à donner à un agent : celles qu'on nomme, ou toutes sauf les outils privés."""
    if noms is None:
        return [o for o in OUTILS if o["function"]["name"] not in PRIVES]
    return [o for o in OUTILS if o["function"]["name"] in noms]


def executer(nom, args, permis=None):
    """Exécute l'outil demandé par le cerveau. Ne lève jamais d'erreur : la renvoie au cerveau.
    permis = les outils que CET agent a le droit d'utiliser. Le contrôle est fait ici, dans le code :
    même si le cerveau « invente » un appel à un outil qu'on ne lui a pas donné, il est refusé."""
    if args is None:
        return {"erreur": "Arguments illisibles : renvoie-les en JSON valide."}
    if nom not in FONCTIONS or (permis is not None and nom not in permis):
        return {"erreur": f"Outil non autorisé pour toi : {nom}"}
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
from . import infos, memoire, bureau, pratique, equipe  # noqa: E402,F401
