# Bots Croix Bleues

16 déc. 2026 · @Keyzac

## Objectif et prérequis

Créer des bots Discord pour le serveur des Croix Bleues Bordeaux, développés avec Claude Code dans VS Code.

- Droits admin sur le serveur : promis prochainement par Patxi, nécessaires pour inviter les bots.
- Passer par un vrai bot Discord, jamais par le token du compte perso : Discord l'interdit et le compte risque le ban.
- Prévenir le collectif de la présence des bots, puisqu'ils lisent les messages de tout le monde.

## Bot 1 : veille des arrêtés de manifestation

Prévenir le collectif dès qu'un arrêté lié à une manifestation à Bordeaux est publié, y compris au dernier moment. Uniquement des informations légales et publiques.

- Source principale : recueil des actes administratifs 2026 de la préfecture de la Gironde.
- Pas de flux RSS trouvé : le bot vérifie la page toutes les quelques minutes et repère les nouveaux PDF.
- Il cherche dans les PDF des mots comme « manifestation », « interdiction » ou « périmètre ».
- Dès qu'un arrêté correspond, il poste le lien dans un salon dédié.

## Points à vérifier

- [ ] Obtenir les droits admin auprès de Patxi.
- [ ] Lister les salons de la charte à exporter.
- [ ] Vérifier si la préfecture relaie aussi les arrêtés ailleurs (réseaux, autre page plus rapide que le recueil).
- [ ] Choisir le salon où le bot 2 publie ses alertes.

## Le script de veille (16 déc. 2026)

Finalement, pas de bot : un simple webhook suffit, puisqu'on veut seulement recevoir les alertes.

- `veille.py` vérifie la page de la préfecture et publie les nouveaux arrêtés (manifestations, regroupements, armes, drones). La tâche Windows « Veille arrêtés Croix Bleues » le lance toutes les 10 minutes quand le PC est allumé et la session ouverte.
- `webhook.txt` contient l'URL du webhook. **Secret** : ne jamais la partager. Pour changer de salon, remplacer l'URL.
- `webhook_test.txt` contient l'URL du salon de test (bot2). La veille ne s'en sert jamais. Secret aussi.
- Les plans en annexe des arrêtés sont joints aux alertes en image.
- `ocr.ps1` lit l'intitulé des arrêtés scannés avec la reconnaissance de texte de Windows.
- `veille.log` garde la trace de chaque passage, `vus.json` la liste de ce qui a déjà été traité.
- Les mots recherchés sont dans `MOTS`, en haut de `veille.py`. Après une modification : `py -3 test_veille.py`.
- Chaque alerte tient en quelques lignes : quoi, quand, où (toutes les rues du périmètre), caméras pour les drones, site d'origine et lien du PDF. Le texte vient d'un scan : le PDF fait foi. Ce que le script ne sait pas lire est signalé « à lire dans le PDF ».
- Le script lit aussi les flux de cinq médias locaux (`PRESSE`). Les arrêtés ne donnent pas les effectifs, ni les Centaure, ni les canons à eau : seule la presse en parle parfois.
- Python a besoin du module `pypdf` (`py -3 -m pip install pypdf`).
- Pour tout arrêter : Planificateur de tâches Windows > « Veille arrêtés Croix Bleues » > Désactiver.

## Installation sur un autre PC (18 déc. 2026)

Le programme est sur GitHub, dans le dépôt privé `EricFristel/bots-croix-bleues`. Le plus simple : demander à Claude « installe la veille des Croix Bleues depuis GitHub ». Les étapes sont dans `CLAUDE.md`.

- L'URL du webhook n'est pas sur GitHub : il faut la recoller dans `webhook.txt`.
- **Une seule veille allumée à la fois**, sinon les alertes arrivent en double. Désactiver la tâche sur l'ancien PC avant de l'activer sur le nouveau.
