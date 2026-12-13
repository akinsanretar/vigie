"""Les oreilles et la voix de Vigie.

- Oreille       : le micro toujours ouvert de l'application de bureau (réveil « Dis Vigie »,
                  fin de phrase détectée au silence, interruption en disant « Vigie »).
- Enregistreur  : micro simple qu'on démarre et arrête à la main (mode terminal).
- transcrire()  : Whisper (sur Groq) transforme la voix en texte.
- parler()      : edge-tts transforme le texte en voix française, puis pygame la joue.
"""
import asyncio
import io
import json
import os
import queue
import re
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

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
               "la relation client, les chatbots. Météo, agenda, mails, briefing du matin. "
               "Prends une note, crée une présentation PowerPoint, un document Word, lance un minuteur.")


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
                      data={"model": MODELE_WHISPER, "language": "fr", "prompt": VOCABULAIRE,
                            "response_format": "verbose_json"},   # détaillé : avec un indice de confiance
                      timeout=60)
    if r.status_code != 200:
        raise Exception(f"Erreur de transcription {r.status_code} : {r.text}")
    resultat = r.json()
    segments = resultat.get("segments")
    if segments is None:
        texte = resultat.get("text", "")
    else:
        # Sur du bruit, Whisper invente des phrases. Chaque segment dit à quel point
        # c'était probablement du silence (no_speech_prob) et à quel point il est sûr (avg_logprob).
        texte = " ".join(seg["text"] for seg in segments
                         if seg.get("no_speech_prob", 0) < SEUIL_SILENCE and seg.get("avg_logprob", 0) > SEUIL_DOUTE)
    return "" if est_hallucination(texte) else texte.strip()


SEUIL_SILENCE = 0.6    # au-dessus : le segment était sans doute du silence ou du bruit
SEUIL_DOUTE = -1.0     # en dessous : Whisper n'était pas sûr de ce qu'il entendait
# Les phrases que Whisper invente classiquement sur du silence (il a appris sur des vidéos sous-titrées)
HALLUCINATIONS = ("sous-titres", "sous-titrage", "amara.org", "merci d'avoir regardé", "abonnez-vous",
                  "merci de votre attention", "à bientôt pour une nouvelle vidéo")


def _normaliser(texte):
    return re.sub(r"[^\w ]", " ", texte.lower()).split()


def est_hallucination(texte):
    """Vrai si le texte ressemble à une invention de Whisper plutôt qu'à ce que tu as dit."""
    bas = texte.lower().strip()
    if not bas or any(h in bas for h in HALLUCINATIONS):
        return True
    # Sur du bruit, Whisper recrache souvent l'indice de vocabulaire qu'on lui a donné.
    mots = _normaliser(texte)
    vocabulaire = set(_normaliser(VOCABULAIRE))
    return len(mots) >= 2 and sum(m in vocabulaire for m in mots) / len(mots) > 0.8


class Oreille:
    """Le micro toujours ouvert de Vigie. Il fonctionne par modes :

    veille   : il n'écoute QUE « Dis Vigie », avec un petit modèle local (Vosk).
               Aucun son ne quitte l'ordinateur dans ce mode.
    question : il enregistre ta phrase et repère quand tu as fini (une seconde de silence).
    parole   : Vigie parle ; il guette « Vigie » pour te laisser l'interrompre.
    attente  : Vigie réfléchit ; il n'analyse rien.
    coupe    : micro coupé par toi ; il n'analyse rien.
    """
    GRAMMAIRE = ["dis vigie", "stop vigie", "vigie", "[unk]"]   # les seuls mots que Vosk cherche
    FIN_SILENCE = 1.0      # secondes de silence = fin de ta phrase
    DUREE_MAX = 15         # durée maximale d'une question, en secondes
    ATTENTE_MAX = 6        # si tu ne dis rien après le réveil, on abandonne
    IGNORER_DEBUT = 0.35   # secondes ignorées au début d'une question : c'est le bip, pas ta voix
    VOIX_MINIMALE = 0.3    # secondes de voix nécessaires : un claquement de porte ne compte pas
    CONFIANCE_REVEIL = 0.6         # certitude exigée pour « Dis Vigie »
    CONFIANCE_INTERRUPTION = 0.9   # bien plus stricte quand Vigie parle : sa propre voix ne doit pas la couper
    DELAI_INTERRUPTION = 1.0       # pas d'interruption possible dans la 1re seconde de sa réponse

    def __init__(self, dossier_modele, sur_reveil, sur_question, sur_interruption):
        self._sur_reveil, self._sur_question, self._sur_interruption = sur_reveil, sur_question, sur_interruption
        self.reveil_disponible = False
        self._reco = None
        if os.path.isdir(dossier_modele):
            import vosk
            vosk.SetLogLevel(-1)
            modele = vosk.Model(dossier_modele)
            # Si un mot manque au vocabulaire du modèle, on écoute librement au lieu d'imposer la grammaire.
            # (Le nom de la méthode varie selon les versions de Vosk : on prend celle qui existe.)
            chercher = getattr(modele, "vosk_model_find_word", None) or getattr(modele, "find_word", None)
            grammaire_ok = chercher is None or all(chercher(m) != -1 for m in ("dis", "vigie", "stop"))
            self._reco = (vosk.KaldiRecognizer(modele, TAUX, json.dumps(self.GRAMMAIRE)) if grammaire_ok
                          else vosk.KaldiRecognizer(modele, TAUX))
            self._reco.SetWords(True)   # chaque mot reconnu arrive avec son indice de confiance
            self.reveil_disponible = True
        self.mode = "veille"
        self._debut_mode = time.monotonic()
        self.niveau = 0.0
        self._bruit = 0.02          # niveau du bruit de fond de la pièce, appris en continu
        self._finir = False
        self._file = queue.Queue()
        self._flux = sd.InputStream(samplerate=TAUX, channels=1, dtype="int16", blocksize=1600,
                                    callback=self._recevoir)
        threading.Thread(target=self._boucle, daemon=True).start()
        self._flux.start()

    def _recevoir(self, indata, frames, temps, statut):
        self._file.put(indata.copy())   # le plus léger possible : l'analyse se fait dans _boucle

    def changer_mode(self, mode):
        if self._reco:
            self._reco.Reset()
        if mode == "question":
            self._morceaux, self._duree, self._silence, self._a_parle, self._finir = [], 0.0, 0.0, False, False
            self._pic, self._voix = 0.0, 0.0
        self._debut_mode = time.monotonic()
        self.mode = mode

    def terminer_question(self):
        """Fin manuelle (bouton ou raccourci), sans attendre le silence."""
        self._finir = True

    def _entend_vigie(self, texte):
        return any(m in texte for m in ("vigie", "vigi", "vichy"))

    def _mot_vigie_sur(self, resultat, confiance):
        """Le mot « vigie » a-t-il été entendu avec assez de certitude ?
        Avec une grammaire de 3 expressions, Vosk range presque n'importe quel son dans l'une d'elles :
        sans ce contrôle, n'importe quel bruit (ou la voix de Vigie) devient « vigie »."""
        mots = resultat.get("result")
        if mots is None:   # pas de détail par mot (ancienne version de Vosk) : on se fie au texte
            return self._entend_vigie(resultat.get("text", ""))
        return any(self._entend_vigie(m["word"]) and m.get("conf", 0) >= confiance for m in mots)

    def _boucle(self):
        while True:
            bloc = self._file.get()
            volume = float(np.sqrt(np.mean(bloc.astype(np.float32) ** 2))) / 3000
            self.niveau = min(1.0, volume)
            mode = self.mode
            if mode in ("veille", "attente", "coupe"):
                self._bruit = 0.9 * self._bruit + 0.1 * volume      # on apprend le bruit de fond de la pièce
            if mode in ("veille", "parole") and self._reco:
                # On ne décide que sur un résultat FINAL (fin d'une expression), qui porte la confiance
                # de chaque mot. Les résultats partiels, plus rapides, déclenchaient trop de fausses alertes.
                if not self._reco.AcceptWaveform(bloc.tobytes()):
                    continue
                res = json.loads(self._reco.Result())
                texte = res.get("text", "")
                if mode == "veille" and "dis" in texte and self._mot_vigie_sur(res, self.CONFIANCE_REVEIL):
                    self.changer_mode("question")
                    self._sur_reveil()
                elif (mode == "parole" and time.monotonic() - self._debut_mode > self.DELAI_INTERRUPTION
                      and self._mot_vigie_sur(res, self.CONFIANCE_INTERRUPTION)):
                    self.changer_mode("question")
                    self._sur_interruption()
            elif mode == "question":
                duree = len(bloc) / TAUX
                self._duree += duree
                if self._duree <= self.IGNORER_DEBUT:   # le bip de réveil ne doit pas compter comme ta voix
                    continue
                self._morceaux.append(bloc)
                # Tu parles si c'est nettement plus fort que le bruit de la pièce
                # ET pas trop loin du volume de ta voix depuis le début de la question.
                parle = volume > max(0.04, self._bruit * 3, self._pic * 0.3)
                self._pic = max(self._pic * 0.99, volume)
                if parle:
                    self._voix += duree
                    self._silence = 0.0
                    if self._voix >= self.VOIX_MINIMALE:   # assez de voix : c'est bien toi qui parles
                        self._a_parle = True
                else:
                    self._silence += duree
                fin = (self._finir or (self._a_parle and self._silence >= self.FIN_SILENCE)
                       or self._duree >= self.DUREE_MAX or (not self._a_parle and self._duree >= self.ATTENTE_MAX))
                if fin:
                    morceaux = self._morceaux if (self._a_parle or self._finir) else []
                    self.mode = "attente"
                    self._sur_question(morceaux)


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


# La voix est préparée phrase par phrase : pendant que Vigie dit la première phrase,
# la suivante est déjà en cours de fabrication. Elle commence donc à parler bien plus tôt.
_coupure = threading.Event()


def _decouper(texte, taille=260):
    """Première phrase seule (pour démarrer vite), puis des morceaux d'environ 260 caractères."""
    phrases = [p for p in re.split(r"(?<=[.!?…])\s+", texte) if p.strip()]
    if not phrases:
        return []
    morceaux, courant = [phrases[0]], ""
    for phrase in phrases[1:]:
        if courant and len(courant) + len(phrase) > taille:
            morceaux.append(courant)
            courant = phrase
        else:
            courant = f"{courant} {phrase}".strip()
    if courant:
        morceaux.append(courant)
    return morceaux


def _fabriquer(texte, fichier):
    asyncio.run(edge_tts.Communicate(texte, VOIX).save(fichier))


def parler(texte):
    _coupure.clear()
    morceaux = _decouper(nettoyer_pour_oral(texte))
    if not morceaux:
        return
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    fichiers = [os.path.join(tempfile.gettempdir(), f"vigie_voix_{i}.mp3") for i in range(3)]
    atelier = ThreadPoolExecutor(max_workers=1)        # un ouvrier qui fabrique la phrase suivante
    en_cours = atelier.submit(_fabriquer, morceaux[0], fichiers[0])
    try:
        for i in range(len(morceaux)):
            en_cours.result()                          # attend que le morceau i soit prêt
            if _coupure.is_set():
                break
            if i + 1 < len(morceaux):
                en_cours = atelier.submit(_fabriquer, morceaux[i + 1], fichiers[(i + 1) % 3])
            pygame.mixer.music.load(fichiers[i % 3])
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy() and not _coupure.is_set():
                pygame.time.wait(50)
            pygame.mixer.music.unload()                # libère le fichier pour la suite
            if _coupure.is_set():
                break
    finally:
        atelier.shutdown(wait=False)


_fichier_bip = None


def bip():
    """Petit son de réveil : tu sais que Vigie t'écoute sans regarder l'écran."""
    global _fichier_bip
    if not _fichier_bip:
        _fichier_bip = os.path.join(tempfile.gettempdir(), "vigie_bip.wav")
        t = np.linspace(0, 0.12, int(22050 * 0.12), False)
        onde = (np.sin(2 * np.pi * 880 * t) * np.hanning(len(t)) * 12000).astype(np.int16)
        with wave.open(_fichier_bip, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(onde.tobytes())
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    pygame.mixer.Sound(_fichier_bip).play()


def arreter_parole():
    """Coupe Vigie au milieu d'une phrase (quand tu lui reparles, par exemple)."""
    _coupure.set()
    if pygame.mixer.get_init():
        pygame.mixer.music.stop()
