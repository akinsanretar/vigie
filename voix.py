"""Les oreilles et la voix de Vigie.

- Enregistreur : démarre et arrête le micro à la demande (bouton, raccourci ou touche Entrée),
  et mesure le niveau sonore pour animer l'interface.
- transcrire()  : Whisper (sur Groq) transforme la voix en texte.
- parler()      : edge-tts transforme le texte en voix française, puis pygame la joue.
"""
import asyncio
import io
import os
import re
import tempfile
import wave

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"  # évite le message d'accueil de pygame

import edge_tts
import numpy as np
import pygame
import requests
import sounddevice as sd

TAUX = 16000                   # Whisper travaille en 16 kHz, mono : inutile d'enregistrer plus fin
VOIX = "fr-FR-HenriNeural"     # autres voix françaises : fr-FR-DeniseNeural, fr-FR-EloiseNeural
MODELE_WHISPER = "whisper-large-v3-turbo"
DUREE_MINIMALE = 0.5           # en secondes : en dessous, on considère que tu n'as rien dit

# Indice de vocabulaire pour Whisper : il oriente sa façon d'entendre le jargon de nos conversations.
# Ajoute ici les mots qu'il transcrit mal (max ~224 tokens).
VOCABULAIRE = ("Conversation avec Vigie, mon assistant personnel. Bourse : ETF, PEA, action, cours, "
               "Nvidia, Apple, Microsoft, Trade Republic, je détiens, je suis ce titre. "
               "Veille : quoi de neuf sur l'IA, les agents IA, l'intelligence artificielle, "
               "la relation client, les chatbots. Météo, agenda, mails, briefing du matin.")


# ---------- LES OREILLES ----------
class Enregistreur:
    """Un micro qu'on démarre et qu'on arrête quand on veut."""

    def __init__(self):
        self.morceaux = []
        self.niveau = 0.0      # volume actuel entre 0 et 1, lu par l'interface pour animer le radar
        self.flux = None

    def _recevoir(self, indata, frames, temps, statut):
        self.morceaux.append(indata.copy())   # le micro livre le son par petits morceaux
        volume = float(np.sqrt(np.mean(indata.astype(np.float32) ** 2)))
        self.niveau = min(1.0, volume / 3000)

    def demarrer(self):
        self.flux = sd.InputStream(samplerate=TAUX, channels=1, dtype="int16", callback=self._recevoir)
        self.flux.start()

    def arreter_et_transcrire(self, groq_key):
        self.flux.stop()
        self.flux.close()
        return transcrire(self.morceaux, groq_key)


def transcrire(morceaux, groq_key):
    if not morceaux:
        return ""
    audio = np.concatenate(morceaux)
    if len(audio) < TAUX * DUREE_MINIMALE:
        return ""
    # On range le son dans un fichier WAV, en mémoire (rien n'est écrit sur le disque)
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)          # int16 = 2 octets par échantillon
        w.setframerate(TAUX)
        w.writeframes(audio.tobytes())
    tampon.seek(0)
    r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                      headers={"Authorization": f"Bearer {groq_key}"},
                      files={"file": ("question.wav", tampon, "audio/wav")},
                      data={"model": MODELE_WHISPER, "language": "fr", "prompt": VOCABULAIRE},
                      timeout=60)
    if r.status_code != 200:
        raise Exception(f"Erreur de transcription {r.status_code} : {r.text}")
    return r.json()["text"].strip()


def ecouter(groq_key):
    """Version terminal : Entrée pour arrêter."""
    rec = Enregistreur()
    rec.demarrer()
    input("🎙️  Je t'écoute... (Entrée pour arrêter)")
    return rec.arreter_et_transcrire(groq_key)


# ---------- LA VOIX ----------
def nettoyer_pour_oral(texte):
    """Enlève ce qui se lit mal à voix haute (puces de liste, symboles).
    Une puce est un tiret SUIVI D'UN ESPACE : « -0,69 % » garde donc son signe moins."""
    lignes = [re.sub(r"^\s*[-•*]\s+", "", ligne).strip() for ligne in texte.splitlines()]
    return " ".join(l for l in lignes if l).replace("*", "").replace("#", "")


def parler(texte):
    fichier = os.path.join(tempfile.gettempdir(), "vigie_reponse.mp3")
    asyncio.run(edge_tts.Communicate(nettoyer_pour_oral(texte), VOIX).save(fichier))
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    pygame.mixer.music.load(fichier)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():   # on attend la fin de la phrase avant de rendre la main
        pygame.time.wait(100)
    pygame.mixer.music.unload()            # libère le fichier pour la prochaine réponse


def arreter_parole():
    """Coupe Vigie au milieu d'une phrase (quand tu lui reparles, par exemple)."""
    if pygame.mixer.get_init():
        pygame.mixer.music.stop()
