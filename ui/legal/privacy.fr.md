# Confidentialité — PC Command | System

Éditeur : Mr-Aurevo-X · Produit : PC Command | System (dépôt Hub-Systeme)

PC Command | System tourne sur votre PC. Pas de compte, pas d'analytique, pas de télémétrie, pas
de rapport de plantage. L'éditeur (Mr-Aurevo-X) n'a aucun serveur et ne reçoit aucune donnée de
l'app. En cas de doute, la version anglaise (`PRIVACY.md`) fait foi.

## 1. Connexions réseau faites par le Hub

Le Hub fait un seul type de connexion sortante :

| Quand | Hôte | Ce qui est envoyé |
|---|---|---|
| À l'ouverture de la fenêtre, **seulement si** « Vérifier les nouvelles versions sur GitHub » est activé dans À propos (activé par défaut) | `api.github.com` | Une requête HTTPS `GET /repos/Mr-Aurevo-X/Hub-Systeme/releases/latest`. GitHub voit votre adresse IP, un en-tête `User-Agent` avec le nom et la version du Hub, et les en-têtes HTTPS habituels. Rien sur votre PC, vos fichiers ou vos réglages n'est envoyé. La [déclaration de confidentialité de GitHub](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement) s'applique. |

Désactivez la vérification dans À propos et le Hub ne fait plus aucune connexion sortante. Les
outils de nettoyage, disque, mémoire, processus, désinstallation et administration n'utilisent
jamais le réseau.

**Serveur local de métriques.** Pour l'accueil en direct (CPU, RAM, GPU, disques), le Hub écoute
sur `127.0.0.1:8765` (ou un autre port libre), sur votre PC uniquement. Il est injoignable depuis
le réseau, ne répond qu'aux requêtes adressées à `127.0.0.1` ou `localhost` et s'arrête à la
fermeture du Hub.

## 2. Liens que vous choisissez d'ouvrir

Ils s'ouvrent dans votre navigateur, seulement quand vous cliquez. Le site ouvert voit ce que
toute visite envoie (au moins votre adresse IP), selon sa propre politique :

- `github.com` : le dépôt Hub-Systeme et ses releases (À propos, bandeau de mise à jour) ;
- `discord.com` : le bouton Discord facultatif.

La fenêtre des dons crypto copie seulement une adresse dans le presse-papiers. Rien n'est envoyé.

## 3. Ce que le Hub ne contrôle pas

- **Les programmes qu'il lance.** Désinstalleurs, outils Windows (PowerShell, SFC, DISM,
  Planificateur de tâches) et autres apps Mr-Aurevo-X ouvertes depuis le Hub tournent comme des
  programmes à part.
- **L'installeur.** Il ne télécharge rien. Le runtime Microsoft Edge WebView2 dont le Hub a
  besoin fait partie de Windows 10/11 ; s'il manque, installez-le vous-même depuis Microsoft.
- **WebView2.** L'interface est affichée par Microsoft Edge WebView2, un composant de Windows
  soumis aux conditions de confidentialité de Microsoft et à vos réglages de diagnostic Windows.

## 4. Données enregistrées sur votre PC

| Chemin | Contenu |
|---|---|
| `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` | Couleur d'accent, langue et choix de vérification des versions, partagés avec les autres apps Mr-Aurevo-X. Le Hub en administrateur le lit seulement |
| `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\Data\<identifiant de votre compte Windows>\` | Ce que le Hub en administrateur (toujours le cas du Hub installé) enregistre : les réglages que vous y changez (`user-settings.json`, prioritaire sur le fichier partagé), l'instantané SpaceDiff (`spacediff-snapshot.json`) et le dernier rapport de batterie (`battery-report.html`). Seuls les administrateurs peuvent modifier ces dossiers ; votre compte peut lire le dernier. Rien n'est alors écrit dans `%LOCALAPPDATA%` ni `%TEMP%` |
| `%LOCALAPPDATA%\Mr-Aurevo-X\SpaceDiff\snapshot.json` | Seulement si vous prenez un instantané SpaceDiff sans droits admin : taille et espace libre de vos disques fixes, avec l'heure |
| `%TEMP%\battery-report-<heure>.html` | Seulement si vous créez un rapport de batterie (`powercfg` de Windows) sans droits admin |
| `C:\Program Files\Hub-Systeme\_internal\backend\tools\winclean_runtime\logs\` | Journaux, listes d'annulation et rapports HTML de SystemClean, gardés jusqu'à la désinstallation du Hub (le désinstalleur les supprime) ; aussi chaque requête SystemClean et sa réponse (`winclean-in-*.json`, `winclean-out-*.json`), supprimées dès la fin de l'action. (Zip portable : le même dossier sous `_internal`, à côté de l'exe ; depuis les sources : `backend\tools\winclean_runtime\logs`.) |
| `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\WebView2\<identifiant de votre compte Windows>\` | Données de l'interface (WebView2, mode privé : ni cookies, ni cache, ni stockage gardés) du Hub en administrateur, ce qui est toujours le cas du Hub installé. Seuls les administrateurs peuvent modifier ces dossiers ; le dernier laisse votre compte écrire pour WebView2. Le Hub ne le supprime pas à la fermeture (une suppression en administrateur dans un dossier où votre compte peut écrire n'est pas sûre) |
| `%LOCALAPPDATA%\Mr-Aurevo-X\Hub-Systeme\WebView2\` | Les mêmes données quand le Hub tourne sans droits admin : supprimées à la fermeture du Hub |
| `C:\Program Files\Hub-Systeme\` | Le programme installé (version installeur) |

Le Hub **lit** aussi, sans les modifier : `%LOCALAPPDATA%\PCCommand\version.json` si une ancienne
version en a laissé un, et, pour la carte BlackBox de l'accueil,
`%LOCALAPPDATA%\Mr-Aurevo-X\blackbox.json` et `%ProgramData%\BlackBox\etat.json` si l'app BlackBox
(séparée) est installée.

À propos → « Chemins locaux » liste ces dossiers.

## 5. Tout supprimer

1. Désinstallez le Hub depuis Paramètres Windows → Applications (ou supprimez le dossier portable).
2. Supprimez `%LOCALAPPDATA%\Mr-Aurevo-X\SpaceDiff\`.
3. Supprimez `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` si aucune autre app Mr-Aurevo-X ne
   l'utilise.
4. Supprimez `%LOCALAPPDATA%\Mr-Aurevo-X\Hub-Systeme\` s'il est encore là (Hub arrêté avant d'avoir pu nettoyer).
5. Supprimez `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\` (données WebView2 et fichiers du Hub en administrateur ; droits administrateur nécessaires).

Comme l'éditeur ne détient aucune donnée sur vous, il n'y a rien à demander ni à effacer de son
côté.

## 6. Contact

Questions : ouvrez une issue sur <https://github.com/Mr-Aurevo-X/Hub-Systeme/issues>.
Problèmes de sécurité : voir `SECURITY.md` (signalement privé).
