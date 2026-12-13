r"""Relie ton PC à l'équipe de nuit qui travaille sur GitHub (dépôt privé vigie-nuit).

    .venv\Scripts\python installer_cloud.py https://github.com/akinsanretar/vigie-nuit

Ce que fait ce script :
1. met de côté l'ancien dossier Documents\Espace Vigie\Équipe (s'il existe) ;
2. le remplace par une copie (un « clone ») de ton dépôt privé ;
3. y reprend les propositions de l'ancien dossier, pour ne rien perdre ;
4. retire le réveil nocturne du PC : c'est désormais GitHub qui fait travailler l'équipe.

La première fois, Git ouvrira une fenêtre pour te connecter à GitHub : c'est normal,
le dépôt est privé. Tu te connectes toi-même ; le script ne voit jamais ton mot de passe.
"""
import subprocess
import sys

from equipe import stockage, synchro


def main():
    if len(sys.argv) < 2 or not sys.argv[1].startswith("https://github.com/"):
        raise SystemExit("Donne l'adresse de ton dépôt privé, ex : "
                         "installer_cloud.py https://github.com/akinsanretar/vigie-nuit")
    adresse = sys.argv[1].removesuffix("/")
    dossier = stockage.DOSSIER

    if synchro.est_relie():
        print("Ton PC est déjà relié. Synchronisation…")
        print(synchro.synchroniser())
        return

    anciennes = []
    if dossier.exists():
        anciennes = stockage._lire(stockage.FICHIER_FILE, [])
        sauvegarde = dossier.with_name("Équipe (avant le cloud)")
        n = 2
        while sauvegarde.exists():
            sauvegarde, n = dossier.with_name(f"Équipe (avant le cloud {n})"), n + 1
        dossier.rename(sauvegarde)
        print(f"Ancien dossier mis de côté : {sauvegarde}")

    print("Copie du dépôt privé (une fenêtre de connexion GitHub peut s'ouvrir)…")
    r = subprocess.run(["git", "clone", adresse + ".git", str(dossier)])
    if r.returncode:
        raise SystemExit("La copie a échoué. Vérifie l'adresse et que tu es bien connecté à GitHub.")

    if anciennes:
        actuelles = stockage._lire(stockage.FICHIER_FILE, [])
        stockage._ecrire(stockage.FICHIER_FILE, synchro.fusionner(anciennes, actuelles))
        print(f"{len(anciennes)} ancienne(s) proposition(s) reprise(s).")
    print("Premier envoi vers GitHub…", synchro.synchroniser())

    if sys.platform == "win32":   # le réveil local ne sert plus : GitHub s'en charge
        from installer_nuit import NOM_TACHE
        subprocess.run(["schtasks", "/Delete", "/TN", NOM_TACHE, "/F"], capture_output=True)
        print("Réveil nocturne du PC retiré : l'équipe travaille maintenant sur GitHub.")
    print("C'est relié ! Les propositions de la nuit arriveront dans Vigie à son ouverture.")


if __name__ == "__main__":
    main()
