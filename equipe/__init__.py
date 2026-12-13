"""L'équipe de Vigie : des agents spécialisés qui travaillent la nuit.

  stockage.py   la file de validation, les rapports, le journal (rien n'est envoyé dehors)
  membres.py    qui fait partie de l'équipe : mission, instructions, outils prêtés
  chef.py       le chef d'orchestre : fait travailler chaque membre, puis écrit le rapport

Principe de gouvernance : un spécialiste ne fait que PROPOSER. Les propositions attendent dans
une file ; seul l'utilisateur décide (oui / non). Rien ne part sans son accord.
"""
