"""Le cerveau générique : appeler le modèle, et la boucle observer -> décider -> agir.

Il ne sait pas QUI il fait tourner. Vigie, la veilleuse Iris ou un futur spécialiste
utilisent tous cette même boucle ; seuls changent leurs instructions et les outils qu'on leur prête.
C'est ce qui permet d'ajouter un membre à l'équipe sans réécrire de code.
"""
import re
import time

import requests

from api_groq import attente_conseillee
from config import EFFORT, GROQ_KEY, MODELES
from outils import en_texte, executer, lire_arguments


class CerveauIndisponible(Exception):
    pass


def appeler_cerveau(messages, outils, patience=0):
    """Essaie chaque modèle de la liste : si le premier est saturé ou en panne, on passe au suivant.

    patience = combien de secondes on accepte d'attendre au total quand Groq dit « trop vite » (429).
    Pour toi, en direct, on n'attend pas : on change de modèle. La nuit, personne n'attend :
    mieux vaut patienter une minute que d'abandonner le travail."""
    derniere_erreur = ""
    for modele in MODELES:
        essais = 0
        while essais < 6:
            essais += 1
            try:
                r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                                  headers={"Authorization": f"Bearer {GROQ_KEY}"},
                                  json={"model": modele, "messages": messages, "tools": outils,
                                        "reasoning_effort": EFFORT},
                                  timeout=60)
            except requests.RequestException as e:
                derniere_erreur = f"connexion impossible ({e.__class__.__name__})"
                time.sleep(1)
                continue
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]
            derniere_erreur = f"erreur {r.status_code} : {r.text[:200]}"
            if r.status_code == 429:
                attente = attente_conseillee(r)
                if attente is not None and attente <= patience:
                    patience -= attente
                    time.sleep(attente + 0.5)
                    continue
                if essais < 2 and patience == 0:
                    time.sleep(1.5)
                    continue
                break   # attente trop longue (quota du jour épuisé...) : on tente le modèle suivant
            if r.status_code >= 500:   # panne passagère : on réessaie un peu
                time.sleep(1.5 * essais)
                if essais < 2:
                    continue
                break
            if r.status_code == 400 and "tool" in r.text.lower() and essais < 2:
                continue   # le modèle a mal formulé un appel d'outil : un nouvel essai suffit souvent
            break          # autre erreur (clé invalide...) : inutile d'insister avec ce modèle
    raise CerveauIndisponible(f"Le cerveau ne répond pas : {derniere_erreur}")


# La consigne « pas de Markdown » augmente les chances, mais ne garantit rien.
# Ce qui doit être garanti se code : on nettoie donc la réponse.
def nettoyer_markdown(texte):
    texte = re.sub(r"\*\*(.+?)\*\*", r"\1", texte)                         # **gras**
    texte = re.sub(r"__(.+?)__", r"\1", texte)                             # __gras__
    texte = re.sub(r"^[ \t]*#{1,6}[ \t]*", "", texte, flags=re.MULTILINE)  # # titres
    return texte.replace("`", "")                                          # `code`


def ne_rien_afficher(nom, args):
    pass


def boucle(instructions, conversation, outils, evenement=ne_rien_afficher, tours_max=10, vue=None, patience=0):
    """Fait travailler un agent jusqu'à ce qu'il réponde sans demander d'outil.

    instructions : texte, ou fonction qui le fabrique (reconstruit à chaque tour)
    conversation : liste de messages ; on y ajoute les appels d'outils et la réponse finale
    outils       : les fiches des outils prêtés à CET agent (et à lui seul)
    vue          : facultatif, transforme la conversation avant envoi (raccourcir, dater...)
    patience     : secondes d'attente acceptées si Groq demande de ralentir (utile la nuit)
    Renvoie (texte final, conversation complétée)."""
    permis = {o["function"]["name"] for o in outils}
    for _ in range(tours_max):
        consigne = instructions() if callable(instructions) else instructions
        messages = [{"role": "system", "content": consigne}] + (vue(conversation) if vue else conversation)
        reponse = appeler_cerveau(messages, outils, patience)
        if not reponse.get("tool_calls"):
            texte = nettoyer_markdown(reponse.get("content") or "").strip() or "C'est fait."
            conversation.append({"role": "assistant", "content": texte})
            return texte, conversation
        conversation.append({"role": "assistant", "content": reponse.get("content") or "",
                             "tool_calls": reponse["tool_calls"]})
        for appel in reponse["tool_calls"]:
            nom = appel["function"]["name"]
            args = lire_arguments(appel["function"].get("arguments"))
            evenement(nom, args or {})          # l'interface affiche la pastille pendant que l'outil travaille
            resultat = executer(nom, args, permis)
            conversation.append({"role": "tool", "tool_call_id": appel["id"], "content": en_texte(resultat)})
    return "Je n'ai pas réussi à conclure : reformule ou découpe ta demande.", conversation
