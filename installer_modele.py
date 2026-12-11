"""Télécharge le petit modèle français de Vosk (41 Mo) dans le dossier modeles/.

C'est lui qui détecte « Dis Vigie », directement sur ton ordinateur.
Lancer une seule fois :  python installer_modele.py
"""
import io
import os
import zipfile

import requests

NOM = "vosk-model-small-fr-0.22"
URL = f"https://alphacephei.com/vosk/models/{NOM}.zip"
DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modeles")


def main():
    cible = os.path.join(DOSSIER, NOM)
    if os.path.isdir(cible):
        print("Modèle déjà installé :", cible)
        return
    os.makedirs(DOSSIER, exist_ok=True)
    print("Téléchargement du modèle français de Vosk (41 Mo)...")
    r = requests.get(URL, stream=True, timeout=60)
    r.raise_for_status()
    total, recu, tampon = int(r.headers.get("content-length", 0)), 0, io.BytesIO()
    for morceau in r.iter_content(1 << 20):
        tampon.write(morceau)
        recu += len(morceau)
        if total:
            print(f"\r  {recu * 100 // total} %", end="")
    print("\nDécompression...")
    zipfile.ZipFile(tampon).extractall(DOSSIER)
    print("Modèle installé :", cible)


if __name__ == "__main__":
    main()
