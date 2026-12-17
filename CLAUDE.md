# Bots Croix Bleues : consignes pour Claude

Alertes Discord pour le collectif des Croix Bleues Bordeaux. Lire aussi `README.md` (objectif, fonctionnement, en français simple pour l'utilisateur).

## Installer sur un nouveau PC
1. Cloner le dépôt privé : `git clone https://github.com/EricFristel/bots-croix-bleues.git`, dans un dossier stable (la tâche planifiée pointe dessus).
2. Demander à l'utilisateur l'URL du webhook et l'écrire dans `webhook.txt`. Il la retrouve dans Discord : paramètres du salon > Intégrations > Webhooks > Copier l'URL. Ne jamais l'afficher, la committer ni la mettre ailleurs.
3. Lancer `powershell -ExecutionPolicy Bypass -File installer.ps1`. Le script installe pypdf, lance les tests et crée `vus.json` sans rien publier, pour que le premier passage ne republie pas la semaine écoulée.
4. **Une seule veille active à la fois**, sinon chaque alerte arrive en double. Avant `installer.ps1 -Planifier`, faire désactiver la tâche « Veille arrêtés Croix Bleues » sur l'autre PC, ou demander à l'utilisateur.

Prérequis : Windows 10 ou 11 (l'OCR passe par `ocr.ps1` et la reconnaissance de texte de Windows, langue française installée), Python 3.10 ou plus avec le lanceur `py`.

## Fichiers
- `veille.py` : un passage complet (préfecture, puis presse), lancé toutes les 10 minutes par la tâche planifiée. `--init` marque tout comme vu sans publier.
- `test_veille.py` : `py -3 test_veille.py` après toute modification des motifs (`MOTS`, `MANIF`, `MOYENS`…).
- `ocr.ps1` : OCR des arrêtés scannés et images des plans en annexe.
- Non versionnés (`.gitignore`) : `webhook.txt` et `webhook_test.txt` (secrets), `vus.json` (état propre à chaque PC), `veille.log`.

## Règles à garder
- Webhook Discord, jamais de token de compte perso (interdit par Discord, risque de ban). `allowed_mentions` vide : aucune mention.
- Tester sur `webhook_test.txt` (salon de test), jamais sur le salon du collectif. Publier dans le salon du collectif seulement si l'utilisateur le demande.
- Informations légales et publiques uniquement. Distinguer toujours officiel (arrêtés, sites en gouv.fr), presse (même publique, comme ICI ou France 3) et appels en ligne non confirmés.
- Le PDF fait foi : ce que l'OCR lit mal est signalé « à lire dans le PDF », jamais deviné.
- Sites interrogés avec mesure (un passage toutes les 10 minutes au plus). Un site qui refuse l'accès automatique (Sud Ouest, interieur.gouv.fr) n'est pas contourné.
- Limites Discord : 2 000 caractères par message, 4 000 par description d'encart, 10 Mo de pièces jointes.

## Créer un nouveau bot à partir de celui-ci
Reprendre le même modèle : un script Python sans serveur, lancé par une tâche planifiée Windows, qui publie par webhook et garde dans un fichier JSON ce qu'il a déjà traité.
- Un dossier ou un script par bot dans ce dépôt, avec son propre fichier d'état et son propre webhook (fichiers ajoutés au `.gitignore`).
- Réutiliser `telecharge`, `publie`, `enregistre` et `simplifie` de `veille.py` plutôt que les réécrire.
- Prévoir une initialisation sans publication et un petit fichier de tests, comme ici.
- Un vrai bot Discord (qui lit ou répond aux messages) demande une application sur le portail développeur Discord et les droits d'administration du serveur. Prévenir le collectif quand un bot lit les messages.
