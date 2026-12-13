"""Vigie en mode vocal (talkie-walkie).

Lancer :  python vigie_vocale.py
Entrée pour parler, Entrée pour arrêter. Dis « au revoir » ou tape « quitter » pour sortir.

Le cerveau (agent) vient de vigie.py : seule l'interface change, pas l'intelligence.
"""
from vigie import GROQ_KEY, agent, charger_historique
from voix import ecouter, parler

MOTS_DE_SORTIE = {"quitter", "au revoir", "stop", "bonne nuit"}


def main():
    print("Vigie vocale est prête.")
    print("Appuie sur Entrée pour parler (ou tape « quitter » puis Entrée).")
    historique = charger_historique()
    while True:
        commande = input("\n⏎  Entrée pour parler > ").strip().lower()
        if commande in {"quitter", "exit", "q"}:
            break
        try:
            question = ecouter(GROQ_KEY)
            if not question:
                print("Je n'ai rien entendu.")
                continue
            print(f"Toi (voix) > {question}")
            if question.lower().strip(" .!?") in MOTS_DE_SORTIE:
                parler("À plus tard !")
                break
            reponse, historique = agent(question, historique)
            print(f"\nVigie > {reponse}")
            parler(reponse)
        except Exception as e:
            print(f"\n⚠️ Problème : {e}")
    print("\nÀ plus tard !")


if __name__ == "__main__":
    main()
