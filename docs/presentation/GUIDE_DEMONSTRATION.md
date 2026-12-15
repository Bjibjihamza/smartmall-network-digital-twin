# SmartMall — guide de démonstration

Guide de la **visite complète** (53 séquences). Pour la démonstration de soutenance, que la touche `P` ouvre par défaut, voir [`GUIDE_SOUTENANCE.md`](GUIDE_SOUTENANCE.md). La visite complète s'ouvre depuis la carte de la soutenance (`M`, bouton « Visite complète ») ou par l'adresse `#presentation=visite`.

Pour le présentateur. Il n'est pas affiché dans l'interface. Les séquences et leur ordre sont dans `PRESENTATION_MAP.md`, et le texte oral de chaque séquence dans `PRESENTATION_SCRIPT.md`. Ces deux fichiers sont générés depuis le script de la présentation.

## Avant la séance

1. Démarrer la VM, puis lancer `.\smartmall.ps1 -Regie`. Attendre « serveur prêt ». La première fenêtre arrive en 40 à 55 s.
2. Si la VM ne répond pas, le lanceur passe en rejeu seul et le dit. Les chapitres 1 à 4 restent entièrement jouables.
3. Appuyer sur `P`, ouvrir la carte (`M`) et choisir « Visite complète », puis appuyer sur `F` pour le plein écran.
4. Facultatif, avec deux écrans : la fenêtre présentateur (bouton dans la carte, `M`) s'ouvre sur l'écran du portable. Elle affiche la note, la séquence suivante et les boutons Précédent, Suivant et Reprendre. L'écran projeté n'affiche aucune note.

## Commandes

| Touche | Effet |
|---|---|
| `Page suiv.` / `Page préc.` | Séquence suivante ou précédente, en passant d'un chapitre au suivant (les télécommandes envoient ces touches) |
| `Alt+1` … `Alt+5` | Début d'un chapitre |
| `M` | Carte de la présentation : chapitres, séquences, position ; un clic va à une séquence |
| `R` | Reprendre la séquence en cours après une exploration libre (bouton « Reprendre » dans la barre) |
| `N` | Notes du présentateur, sur l'écran principal (masquées par défaut) |
| `F` | Plein écran (la fenêtre du navigateur doit avoir le focus ; si le navigateur refuse, la barre le dit : utiliser `F11`) |
| `P` | Quitter (l'écran reste tel quel) |
| `1` `2` `3`, clic, molette, `Échap` | Exploration libre, à tout moment |

Aucune séquence n'injecte, ne rétablit, ne suspend ni n'arrête quoi que ce soit sur la VM. Ces actions se font uniquement par un clic dans la régie. Une séquence qui en attend une le dit dans la barre (« Dans la régie : Injecter SW-SEC ») et entoure le bouton correspondant, s'il est utilisable.

## Déroulé

Le présentateur enchaîne avec Suivant. La barre affiche le chapitre, la position dans le chapitre, le titre de la séquence et la position globale (par exemple 19 / 53).

1. **Découverte du Digital Twin** (4 séquences) : bâtiment, zones, un équipement et sa fiche, emplacement physique et connexions réseau en vue combinée.
2. **Infrastructure réseau** (6) : topologie, hiérarchie, bordure / distribution / accès cadrés en 2D, liens principaux et de secours, conception et périmètre émulé, correspondance schéma–bâtiment.
3. **Services métier** (25) : pour chacun des trois services, les étapes du trajet prévu, puis les étapes de l'essai enregistré. L'écran indique toujours s'il s'agit du trajet prévu, de l'essai enregistré (daté) ou de la simulation.
   - **Parking** : zone, lecteur de badge, barrière et capteur, fonctionnement local, passerelle IoT, commande distante et retour de position prévus, puis l'essai « réseau coupé ».
   - **Paiement** : POS-A, sa connexion, la distribution, le trajet prévu, puis l'essai (VLAN 31 sur le trunk, NAT sur R-EDGE, résultat).
   - **Vidéo** : CAM-ENTREE, SW-SEC, le trajet vers le NVR, la consultation, puis l'essai (image, routage par DSW-1, résultat).
4. **Diagnostic IA en rejeu** (9) : modèle, fenêtre sans alerte, apparition de la panne, Top-3, équipements, paire indiscernable, diagnostic à l'aveugle, vérité terrain, retour sans alerte.
   - Les fenêtres sont des enregistrements authentiques, et les hypothèses sont celles du modèle, sans retouche.
   - La séquence « Diagnostic à l'aveugle » ne nomme pas la panne. Le cas choisi est l'enregistrement B, où la cause injectée est classée 2ᵉ, une limite réelle du modèle.
   - La vérité terrain n'apparaît qu'à la séquence suivante.
5. **Diagnostic en direct** (9) : connexion, état initial, injection, première alerte, évolution, localisation, rétablissement, nouvelles fenêtres, délais.
   - Les séquences 5.3 « Injection » et 5.7 « Rétablissement » attendent un clic du présentateur dans la régie.
   - Les autres séquences affichent ce qui s'est réellement passé, par exemple « Pas encore d'alerte depuis l'injection ».
   - Suivant reste possible à tout moment ; rien n'est simulé.
   - La première alerte peut mettre en tête une autre cause que SW-SEC : en DT-04, c'était la NAT sur R-EDGE. C'est un résultat réel, à commenter tel quel.

## Questions du public

- Cliquer, zoomer, changer de vue ou ouvrir une fiche n'interrompt pas la présentation. La barre propose alors « Reprendre », qui rétablit la vue, la sélection et le cadrage de la séquence.
- Pour aller ailleurs dans la présentation, ouvrir la carte (`M`) et cliquer une séquence.

## Si le direct pose problème

| Situation | À l'écran | Que faire |
|---|---|---|
| VM indisponible, échec SSH | « VM indisponible », nouvel essai toutes les 5 s ; les boutons de la régie sont désactivés | Rester au chapitre 4, ou montrer le chapitre 5 en expliquant ce qui serait fait |
| Première fenêtre lente | « Attente de la première fenêtre » et le temps écoulé | Montrer le rejeu, puis revenir avec `Alt+5` |
| Flux interrompu | « Flux interrompu » ; le dernier résultat est grisé et marqué historique | Régie : Reprendre, ou passer au rejeu |
| Serveur arrêté | « Serveur injoignable » | Relancer `.\smartmall.ps1` ; le rejeu a besoin du serveur |

Une fenêtre enregistrée n'est jamais présentée comme du direct : la puce indique toujours « Rejeu » ou « Direct ».

## Après la séance

Lancer `.\smartmall.ps1 -Arreter`. Il vérifie que le collecteur s'est arrêté et qu'aucun namespace ni bridge ne reste sur la VM.
