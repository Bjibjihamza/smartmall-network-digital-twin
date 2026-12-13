# DT-05 — Expérience de présentation

Ajout d'un mode présentation facultatif, construit sur l'application réelle, et correction des défauts relevés pendant l'essai de DT-04.

La chaîne de diagnostic n'a pas changé : modèles, artefacts, données, partitions, seuil, 609 prédictions, 14 paires, contrat, règles de fraîcheur et séparation vérité terrain / orchestration / inférence. La commande suivante ne renvoie aucune différence :

```
git diff dt04-approved -- models data scripts/diagnostic_6_4.py scripts/replay_server_7_1.py scripts/live_vm_7_2.py scripts/live_server_7_2.py scripts/enterprise_diagnostic_inputs.py
```

Référence DT-04 : tag `dt04-approved` (98d0f60).

## 1. Mode présentation

**Accès**
- Un bouton discret dans l'en-tête (icône écran, à côté de l'aide), ou la touche `P`. Le dock n'est pas modifié.
- En mode présentation, une barre d'étapes apparaît au-dessus du dock : précédente, étapes 1 à 5, suivante, plein écran et quitter.
- Sous 1440 px, seule l'étape courante garde son nom.

**Raccourcis**

| Touche | Effet |
|---|---|
| `P` | Entrer ou quitter |
| `Page suiv.` / `Page préc.` | Étape suivante ou précédente (touches des télécommandes) |
| `Alt+1` … `Alt+5` | Aller à une étape (touche physique : fonctionne en AZERTY et en QWERTY) |
| `F` | Plein écran |

- Aucun conflit avec les touches existantes (`1` `2` `3`, flèches, espace, `C`, `D`, `L`, `V`, `?`, `Échap`).
- Les raccourcis sont ignorés pendant la saisie dans un champ.
- L'état de la présentation est inscrit dans l'adresse (`presentation=N`) et survit au rechargement.

**Les cinq étapes** (`viewer/enterprise/presentation.js`, des fonctions pures)

| Étape | Vue | Panneau | Source du diagnostic |
|---|---|---|---|
| 1 Jumeau numérique | 3D, vue générale | aucun | aucune |
| 2 Infrastructure réseau | 2D, légende (émulé / conception) | aucun | aucune |
| 3 Services métier | 3D | Services : le présentateur choisit un usage | aucune |
| 4 Diagnostic IA · rejeu | combinée | Diagnostic | rejeu |
| 5 Diagnostic IA · direct | combinée | Diagnostic et régie ouverte | direct |

Chaque étape arrange l'écran avec les fonctions existantes : `setMode`, `openDiag`, `openLive` et les panneaux. Aucune logique de diagnostic, de rejeu ou de visualisation n'est dupliquée, et l'application reste entièrement interactive à toutes les étapes.

**Gestion des états**
- **Entrée** : l'étape de départ correspond à ce qui est déjà à l'écran (direct → 5, rejeu → 4, usage ou trajet → 3, 2D → 2, sinon 1). Rien de ce qui tourne n'est interrompu.
- **Changement d'étape** : seuls des états d'affichage sont quittés.
  - Rejeu : il garde son scénario, sa fenêtre et le mode à l'aveugle pour un retour ultérieur.
  - Direct : seul l'affichage du flux s'arrête. La session de la VM continue, et le retour à l'étape 5 réaffiche la dernière fenêtre et la chronologie.
  - Usage ou trajet en cours : il est fermé.
  - Sélection : elle est effacée.
- **Sortie** : l'écran reste tel qu'il est (rejeu, direct, sélection). Le plein écran est quitté. Aucune action n'est envoyée.
- **Aucune action opérateur** : une étape n'injecte, ne rétablit, ne suspend et n'arrête rien ; revenir à une étape ne répète rien. La régie est seulement ouverte pour l'affichage à l'étape 5.
- **Passage direct / rejeu explicite** : « Ouvrir le rejeu », le dock ou `D` / `L` mènent à l'étape correspondante. La barre d'étapes et la puce de l'en-tête indiquent toujours la source.
- **Garanties conservées** : changer de vue garde le diagnostic, sélectionner un équipement le garde, et réduire un panneau ne coupe pas le flux.

## 2. Panneau Diagnostic IA

- **Résumé toujours visible.** L'en-tête, l'état, la fraîcheur et le résultat (alerte ou absence d'alerte, avec la fenêtre) sont fixés en haut du panneau, qui défile désormais seul. La fiche d'équipement s'affiche dessous, avec son propre défilement. Le défilement automatique qui faisait sortir le résultat de l'écran est supprimé.
- **Ordre** : résumé, Top-3 du modèle, délais du cycle, chronologie de la session, sessions précédentes, détails (scores, mesures indisponibles, historique des fenêtres).
- **Repliés par défaut** : la chronologie, l'historique et les scores. Les informations scientifiques (empreintes, seuil, contrat, vérité terrain) restent dans l'espace technique.
- Le libellé « Non suspecté · État non confirmé » est conservé : un équipement non marqué n'est jamais présenté comme sain.

## 3. Chronologie et délais

- **Une session par lancement du collecteur.** Une session commence à chaque événement « Session démarrée » du journal de la VM (`SMSession.sessions`). Le panneau montre la session courante. Les sessions précédentes sont rangées à part, entières, avec leurs propres délais. Aucune donnée n'est supprimée.
- **Délais par cycle.** Un cycle correspond à une injection et au rétablissement qui la suit. Le panneau affiche le dernier cycle ; des numéros permettent d'en choisir un autre. Pendant la session, une mesure pas encore observée s'affiche « pas encore observé » ; « indisponible » est réservé aux sessions closes.
- **Points de mesure, redéfinis (serveur)**
  - Le journal de la VM horodate le début (`t_debut`) et la fin (`t_fin`) de l'application de la commande. La panne prend effet quelque part entre les deux.
  - **Départ** : `t_fin`, l'instant où le changement est certainement en place. Auparavant, le départ était `t_debut`.
  - **Arrivée** : la réception de la fenêtre par le serveur local.
  - **Intervalle** : le serveur transmet `delai_min_s = réception − t_fin − erreur d'horloge` et `delai_max_s = réception − t_debut + erreur d'horloge`. L'interface affiche cet intervalle, arrondi au dixième, ou une seule valeur quand les deux bornes s'arrondissent pareil.
  - La fermeture de la fenêtre et le temps d'inférence restent donnés à part, dans l'infobulle.

## 4. Autres corrections ergonomiques

- **Régie**
  - Les boutons tiennent dans la carte : libellés courts, retour à la ligne, colonnes qui ne débordent plus. Le libellé complet reste dans l'infobulle et dans la demande de confirmation.
  - La carte se replie : seuls l'état de l'environnement et la dernière action restent visibles. Une confirmation en attente n'est jamais masquée.
  - L'action en cours est signalée sur son bouton.
- **Cadrage 3D d'une alerte**
  - Le cadre couvre au moins 44 × 30 m autour des causes, avec 10 % de marge.
  - À chaque nouvelle fenêtre, la vue ne bouge pas si les causes sont déjà à l'écran.
  - Elle ne bouge plus du tout après un zoom ou un déplacement manuel, jusqu'à « Recentrer » ou un changement d'étape.
- **Étiquettes de zones.** Elles disparaissaient pendant les diagnostics : la classe `routing` posée par toute alerte les masquait. Elles restent désormais visibles, légèrement atténuées, même en vue rapprochée. Les étiquettes des causes restent prioritaires en cas de chevauchement.

## 5. Vérifications

| Suite | Résultat |
|---|---|
| Python, `unittest discover -s tests` | 302 tests, OK (1 ignoré, déjà ignoré avant DT-05) |
| dont reproduction des 609 prédictions (`test_diagnostic_6_4`) et empreintes des artefacts (`test_models_6_3`) | OK |
| dont `test_smartmall_server_dt04` (bornes des délais ajoutées) | 25 tests, OK |
| JS, `node --test tests/js/*.test.js` | 75 tests, OK (dont 14 nouveaux dans `enterprise_dt05.test.js`) |

Couverture des nouveaux tests :

- **Navigation** : entrée et sortie, navigation entre les étapes, étape d'entrée qui conserve ce qui tourne.
- **Aucune action** : une étape ne quitte que des états d'affichage ; ni la navigation ni la sortie n'envoient d'action à la régie et ne touchent au diagnostic.
- **Changement de source** : passer du direct au rejeu par le dock ou les touches mène à l'étape correspondante.
- **Raccourcis** : pas de conflit avec les touches existantes, ignorés pendant la saisie.
- **Adresse** : l'état est inscrit dans l'adresse.
- **Sessions** : chronologies isolées par session sur les mesures réelles DT-04 ; aucun événement perdu ; aucun délai à cheval sur deux sessions.
- **Cycles** : regroupement des délais par injection.
- **Délais** : intervalle d'application et points de mesure.
- **Affichage** : résumé fixé en haut, fiche sous le diagnostic, cadrage, étiquettes, carte de la régie.

**Répétition dans un navigateur réel** (Edge, serveur unifié en rejeu seul), pilotée au clavier et à la souris. Résultat de chaque étape :

| Action | Résultat |
|---|---|
| `P` | Étape 1 |
| `Page suiv.` | Étape 2, en 2D |
| `Page suiv.`, puis essai vidéosurveillance | L'essai s'ouvre |
| `Page suiv.` | Étape 4, rejeu |
| Mode aveugle, puis `→` | Fenêtre 2 ; aucun nom de scénario affiché |
| Sélection de PC-SEC | Le diagnostic reste affiché |
| `Alt+5` | Direct non lancé |
| « Ouvrir le rejeu » | Retour à l'étape 4, même fenêtre, toujours en aveugle |
| `Page préc.`, puis `Page suiv.` | Retour au rejeu, même fenêtre |
| `P` | Sortie ; le rejeu reste affiché |

Aucune erreur dans la console.

**Rendu vérifié** à 1920 × 1080, 1600 × 900, 1280 × 720 et 1024 × 768 (§7).

**Secours vérifié** avec le serveur unifié :
- Rejeu seul : l'étape 5 affiche « Direct non lancé » et « Ouvrir le rejeu ».
- VM injoignable (adresse de test 192.0.2.1) : « VM indisponible », nouvel essai automatique, « Ouvrir le rejeu », régie visible avec toutes ses actions désactivées.

## 6. Cycle direct sur la VM

Le cycle n'est pas encore fait. Pendant ce travail, une session en direct lancée en dehors de mes essais occupait la VM : serveur DT-04 démarré à 20:26 avec la régie. Je ne l'ai ni arrêtée ni pilotée. Le cycle sera ajouté ici dès que la VM sera libre.

Dans la chronologie de cette session, j'ai relevé deux alertes sans injection préalable, à 20:44:11 et 20:50:35, chacune suivie d'une fenêtre saine (20:44:43, 20:52:11). Elles sont signalées sans être analysées ici.

## 7. Captures (`screenshots/`)

| N° | Contenu |
|---|---|
| 01–02 | Étape 1, bâtiment en vue générale, à 1600 px et 1024 px |
| 03–04 | Étape 2, réseau 2D avec la légende, à 1600 px et 1280 px |
| 05 | Étape 3, essai vidéosurveillance enregistré (daté), à 1920 px |
| 06–08 | Étape 4, rejeu en alerte : vue combinée, cadrage 3D, étiquettes de zones gardées pendant le diagnostic |
| 09 | Étape 4, PC-SEC sélectionné : la fiche s'ouvre sous le diagnostic, dont le résumé reste visible (1280 px) |
| 10 | Étape 4, mode aveugle sur une paire indiscernable, à 1024 px |
| 11–12 | Étape 5, VM indisponible : régie compacte et accès au rejeu, à 1600 px et 1024 px |
| 13 | Étape 5, serveur en rejeu seul : « Direct non lancé » et accès au rejeu |

## 8. Limites

- **Cycle direct sur la VM** : non réalisé pour l'instant (§6).
- **Plein écran** : la touche `F` appelle l'API Fullscreen du navigateur. Un navigateur headless ne permet pas de capturer le plein écran ; le basculement a été vérifié par le code, pas par une capture.
- **Vue combinée à 1024 px** : la vue 3D y reste petite. La touche `1` passe en 3D seule sans quitter l'étape.
- **Cohérence de PC-IT** : PC-IT est classé « conception seulement » mais reste une cible candidate du modèle. Non traité, car cela touche les cibles du modèle.
- **Avertissement scikit-learn** : toujours présent ; il relève de DT-06.

## 9. Commits

- `dt04-approved` : 98d0f60, référence DT-04.
- `fe08f3e` : mode présentation, panneau de diagnostic, chronologie par session, délais avec intervalle, cadrage, étiquettes, régie, tests.
