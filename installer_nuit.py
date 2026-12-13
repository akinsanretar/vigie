r"""Installe (ou retire) le réveil de l'équipe de nuit dans le Planificateur de tâches de Windows.

    .venv\Scripts\python installer_nuit.py            -> chaque jour à 5 h 30
    .venv\Scripts\python installer_nuit.py 06:15      -> chaque jour à 6 h 15
    .venv\Scripts\python installer_nuit.py retirer    -> supprime la tâche

Pourquoi le Planificateur ? C'est Windows lui-même qui lance nuit.py à l'heure dite,
même si l'application Vigie est fermée. Deux réglages comptent :
- « démarrer dès que possible si l'heure est passée » : si ton PC était éteint à 5 h 30,
  l'équipe travaille dès que tu l'allumes ;
- « sortir de veille pour exécuter » : si ton PC dort, Windows peut le réveiller (si ton mode
  d'alimentation autorise les « minuteurs de sortie de veille »).
"""
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from xml.sax.saxutils import escape

NOM_TACHE = "Vigie - equipe de nuit"
DOSSIER = os.path.dirname(os.path.abspath(__file__))


def modele_tache(heure):
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")   # sans fenêtre noire
    if not os.path.exists(pythonw):
        pythonw = sys.executable
    demain = (date.today() + timedelta(days=1)).isoformat()
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Vigie : l'equipe de nuit prepare tes propositions du matin.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{demain}T{heure}:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals><Principal id="Auteur"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <Enabled>true</Enabled>
    <WakeToRun>true</WakeToRun>
    <ExecutionTimeLimit>PT30M</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Auteur">
    <Exec>
      <Command>"{escape(pythonw)}"</Command>
      <Arguments>"{escape(os.path.join(DOSSIER, 'nuit.py'))}"</Arguments>
      <WorkingDirectory>{escape(DOSSIER)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def main():
    if sys.platform != "win32":
        raise SystemExit("Le Planificateur de tâches n'existe que sous Windows.")
    choix = sys.argv[1] if len(sys.argv) > 1 else "05:30"
    if choix == "retirer":
        r = subprocess.run(["schtasks", "/Delete", "/TN", NOM_TACHE, "/F"], capture_output=True, text=True)
        print("Tâche retirée." if r.returncode == 0 else f"Impossible : {r.stderr.strip()}")
        return
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", choix):
        raise SystemExit("Heure invalide : écris-la comme 05:30.")
    fichier = os.path.join(tempfile.gettempdir(), "vigie_tache.xml")
    with open(fichier, "w", encoding="utf-16") as f:      # le Planificateur attend de l'UTF-16
        f.write(modele_tache(choix))
    r = subprocess.run(["schtasks", "/Create", "/TN", NOM_TACHE, "/XML", fichier, "/F"],
                       capture_output=True, text=True)
    os.remove(fichier)
    if r.returncode == 0:
        print(f"C'est installé : l'équipe travaillera chaque jour à {choix}.")
        print("Pour vérifier : ouvre « Planificateur de tâches » et cherche « Vigie - equipe de nuit ».")
    else:
        print(f"Windows a refusé : {r.stderr.strip() or r.stdout.strip()}")


if __name__ == "__main__":
    main()
