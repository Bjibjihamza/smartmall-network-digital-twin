# Phase 7.2 : le diagnostic en direct du collecteur de la VM

La phase 7.1 rejouait des fenêtres enregistrées. Ici, le collecteur de la VM SmartMall produit des fenêtres
successives au format du contrat de la 6.4 (`smartmall-diagnostic/1`). Chaque fenêtre fermée est analysée
automatiquement par le même processus `Diagnostician()`, chargé une fois, puis poussée au visualiseur, qui met à jour
les vues 2D et 3D. Le diagnostic et le surlignage n'utilisent que les mesures du collecteur.

Le modèle, le seuil (0,001641) et les 14 paires indiscernables restent ceux du gel `8fa3958`. Le modèle vérifie à son
chargement l'empreinte des fichiers de son manifeste ; il se charge normalement.

## Lancer la démo

Sur le poste Windows, une seule commande copie les scripts du collecteur dans la VM, y lance le collecteur continu
s'il ne tourne pas déjà, charge le modèle et sert le visualiseur :

```powershell
python scripts/live_server_7_2.py --vm <utilisateur>@<adresse-vm> --cle <clé-ssh> --deployer --demarrer
```

`--vm` et `--cle` peuvent aussi venir des variables `SMARTMALL_VM` et `SMARTMALL_VM_CLE`. Ouvrir ensuite
<http://127.0.0.1:8767/#direct>, ou cliquer sur « Direct · VM » (touche `L`). Le rejeu de la 7.1 reste servi par le
même processus (`#diag=parcours`).

L'opérateur agit sur la VM depuis un autre terminal ; le visualiseur n'a aucune de ces commandes :

```powershell
python scripts/live_server_7_2.py commande panne       # arrête SW-SEC (F-OFF-SW-SEC), tout de suite
python scripts/live_server_7_2.py commande retablir
python scripts/live_server_7_2.py commande perdre      # la prochaine fenêtre n'est pas publiée
python scripts/live_server_7_2.py commande suspendre   # le flux s'arrête (fenêtres et battements)
python scripts/live_server_7_2.py commande reprendre
python scripts/live_server_7_2.py commande arreter     # fin après la fenêtre en cours, topologie démontée
```

Le parcours complet de vérification, avec captures et délais, se relance par :

```powershell
python scripts/check_7_2.py
```

## Comment ça marche

```
VM (root)                                         poste Windows, un seul processus Python
live_vm_7_2.py                                    live_server_7_2.py
  essai de la 5.1 : topologie, sondes,              Diagnostician() chargé une fois (0,16 s)
  collecteur (VLAN 60), réseau de gestion            │
  fenêtres de 16 s l'une après l'autre               │ ssh … tail -F flux.jsonl
  à la fermeture + 1 s de grâce :                    ├─ fenêtre → diagnose() → SSE → navigateur
  build_collected() de la 5.1, inchangé  ──────────▶ ├─ battement → fraîcheur
  → direct/flux.jsonl (entrée du contrat seule)      └─ chien de garde, chaque seconde : à jour,
  battement chaque seconde                              périmé, interrompu
  journal.jsonl (commandes, vérité) : reste
  sur la VM
```

- **Collecteur continu** ([`live_vm_7_2.py`](../../scripts/live_vm_7_2.py)). C'est l'essai de la campagne 5.1
  (`enterprise_campaign.essai`), avec la même mise en place et le même démontage, profil `bas`. Un crochet `live`
  remplace seulement les trois fenêtres par une suite de fenêtres. Sans le crochet, la campagne garde ses trois
  fenêtres.
- **Construction des fenêtres.** Chaque fenêtre est construite par `build_collected()`, la fonction même de la
  campagne, sans modification, à partir de ce qui est arrivé au collecteur :
  - journaux des équipements et des serveurs ;
  - battements ;
  - relevés de compteurs par le réseau de gestion.

  Seules les quatre clés du contrat (`fenetre`, `duree_s`, `disponible`, `mesures`) sont publiées. Chaque ligne passe
  par `sanitized()`, qui refuserait toute trace de pilote ou d'étiquette.
- **Serveur direct** ([`live_server_7_2.py`](../../scripts/live_server_7_2.py)). C'est le serveur de rejeu de la 7.1
  étendu. Il suit le fichier de flux de la VM par SSH (`tail -F`) et diagnostique chaque fenêtre à son arrivée. Le
  résultat part vers les navigateurs en Server-Sent Events. Il ajoute trois routes :
  - `GET /api/direct/etat` : instantané de l'état ;
  - `GET /api/direct/flux` : le flux poussé au navigateur ;
  - `POST /api/direct/affiche` : le navigateur y donne l'heure à laquelle il a dessiné chaque fenêtre.
- **Ce que le serveur ne lit jamais.** Il ne lit ni le journal de la VM (commandes, heure de la panne), ni la vérité
  terrain. Un test le vérifie.
- **Horloges.** Le serveur mesure le décalage entre l'horloge de la VM et celle du poste sur la connexion SSH : il
  garde l'échange au plus court aller-retour. Il a mesuré VM − poste = 0,191 s, à 0,9 ms près. Toutes les heures de la
  VM sont corrigées avant le calcul d'un délai.

## Ce que montre l'écran

Une bannière bleue « DIRECT · VM SmartMall » rappelle en permanence l'origine des données, avec le numéro de la
dernière fenêtre et son âge.

Le panneau montre :
- l'état du flux ;
- une bande des dernières fenêtres : vert pas d'alerte, rouge alerte, pointillés fenêtre manquante ;
- la carte de diagnostic ;
- les trois hypothèses classées ;
- les mesures indisponibles ;
- le détail des temps de la fenêtre.

Les deux vues marquent les mêmes cibles qu'en rejeu : rang 1 rouge, 2 orange, 3 ocre. Le cadrage ne bouge que si les
cibles marquées changent.

| État | Quand | Écran |
|---|---|---|
| **À JOUR** | La dernière fenêtre est arrivée à temps. | Normal. |
| **DONNÉES PÉRIMÉES** | La fenêtre suivante n'est pas arrivée : elle est en retard de plus de 4 s sur la fermeture attendue (période + délai de publication), ou elle manque. | Bannière orange ; vues désaturées ; le dernier diagnostic reste affiché, estompé, sous « Dernier état connu », avec la mention « plus garanti ». |
| **FLUX INTERROMPU** | Rien n'arrive de la VM depuis plus de 4 s, ni fenêtre ni battement. Ou la connexion SSH est tombée. Ou le serveur lui-même ne répond plus au navigateur depuis 5 s. | Bannière noire ; vues grisées ; même mention. |
| **EN ATTENTE** | Aucune fenêtre reçue depuis la connexion. | Carte d'attente. |

Le temps ne fait jamais passer l'écran à « À jour », ni une alerte à « pas d'alerte ». Seule une nouvelle fenêtre
valide le fait. Quand une fenêtre manque, la suivante l'indique (« Fenêtres manquantes : n° … ») et la bande la
montre en pointillés.

Il n'y a pas de vérité terrain en direct : l'écran ne sait pas quelle panne l'opérateur a injectée.

## Parcours validé de bout en bout

Le parcours a été joué deux fois avec `check_7_2.py`, sur la VM relancée, avec le navigateur du poste ouvert sur
`#direct`. Les captures viennent du second parcours, à 1600 × 900, vue côte à côte. Chiffres :
[`mesures.json`](../../data/results/enterprise_7_2/mesures.json) (second parcours) et
[`mesures_parcours_1.json`](../../data/results/enterprise_7_2/mesures_parcours_1.json) (premier).

| Fenêtre (2ᵉ parcours) | Ce qui se passe dans la VM | Ce qu'affiche l'écran |
|---|---|---|
| 26 à 28 | réseau sain | à jour, pas d'alerte (score sous le seuil 0,001641) |
| 29 | `panne` 3,5 s après l'ouverture : SW-SEC s'éteint en cours de fenêtre | alerte, mais la cause en tête est « service flux vidéo de CAM-ENTREE arrêté » |
| 30, 31 | SW-SEC éteint toute la fenêtre | alerte, **« Switch SW-SEC éteint » en tête** (0,9966), câble UP1-SW-SEC 2ᵉ, trou noir SW-SEC 3ᵉ ; SW-SEC, U-VID, U-CONS, U-PARK-CMD, U-PARK-RAP et ses 3 interfaces sont indisponibles |
| 32 | `retablir` en cours de fenêtre | alerte encore (fenêtre mi-panne, mi-saine) |
| 33, 34 | réseau rétabli | à jour, pas d'alerte |
| 35 | `perdre` : fenêtre construite mais pas publiée | **données périmées** 5,3 s après la fermeture attendue de la 35 ; le dernier état (34, pas d'alerte) reste estompé |
| 36 | fenêtre suivante | à jour, « Fenêtre manquante : n° 35 » |
| 37 | `suspendre` (plus de fenêtres ni de battements) | **flux interrompu** 4 s après le dernier battement |
| — | `reprendre` 24 s plus tard | les battements reviennent : **données périmées**, pas « à jour » |
| 38, 39 | nouvelle fenêtre valide | à jour, « Fenêtre manquante : n° 37 » |

Le premier parcours a donné exactement la même suite (fenêtres 13 à 26), avec les mêmes causes en tête et les mêmes
transitions d'état.

| Réseau sain | SW-SEC éteint, cause en tête | Même fenêtre, vue réseau 2D |
|---|---|---|
| ![](../../viewer/enterprise/screens/31_direct_sain.png) | ![](../../viewer/enterprise/screens/32_direct_panne_sw_sec.png) | ![](../../viewer/enterprise/screens/33_direct_panne_sw_sec_2d.png) |

| Rétabli | Fenêtre manquante : données périmées | Fenêtre suivante : à jour |
|---|---|---|
| ![](../../viewer/enterprise/screens/34_direct_retabli.png) | ![](../../viewer/enterprise/screens/35_direct_fenetre_manquante.png) | ![](../../viewer/enterprise/screens/36_direct_apres_manquante.png) |

| Flux interrompu | Retour avec une nouvelle fenêtre |
|---|---|
| ![](../../viewer/enterprise/screens/37_direct_flux_interrompu.png) | ![](../../viewer/enterprise/screens/38_direct_retour.png) |

## Délais mesurés

**De la panne à l'alerte affichée.** On mesure depuis l'heure où la commande `panne` a fini de s'appliquer dans la VM
jusqu'à l'heure où le navigateur a dessiné la fenêtre.

| | Parcours 1 | Parcours 2 |
|---|---|---|
| Panne injectée après l'ouverture de la fenêtre | 3,9 s | 3,5 s |
| Panne → première alerte affichée (cause en tête fausse) | **13,5 s** | **14,0 s** |
| Panne → « Switch SW-SEC éteint » en tête, affiché | **29,5 s** | **29,9 s** |
| Rétablissement → première fenêtre sans alerte affichée | 31,2 s | 30,9 s |

Le délai est surtout le temps qui reste avant la fin de la fenêtre en cours : une fenêtre n'est diagnostiquée qu'une
fois fermée. Il va donc d'environ 1,4 s (panne juste avant la fermeture) à environ 17,4 s (panne juste après
l'ouverture). La bonne cause n'arrive en tête qu'avec la première fenêtre entièrement en panne, une fenêtre plus tard,
d'où environ 30 s.

**De la fermeture d'une fenêtre à sa mise à jour dans le navigateur.** 24 fenêtres sur les deux parcours, toutes
dessinées :

| Étape | Médiane | 95ᵉ centile | Max |
|---|---|---|---|
| Fermeture → publication par la VM (grâce de 1 s du collecteur, puis construction) | 1,27 s | 1,35 s | 1,43 s |
| Publication → réception par le serveur (SSH) | 36 ms | 56 ms | 56 ms |
| Réception → diagnostic (inférence du modèle figé) | 56 ms | 111 ms | 150 ms |
| Diagnostic → vues 2D et 3D redessinées dans le navigateur | 15 ms | 88 ms | 92 ms |
| **Total, fermeture → navigateur** | **1,38 s** | **1,57 s** | **1,61 s** |

L'essentiel est la grâce de 1 s du collecteur, voulue : une ligne qui arrive plus tard que la fermeture + 1 s ne
compte pas pour la fenêtre, comme dans la campagne. Le reste du trajet prend environ 0,1 s.

## Ordre des travaux

1. **Le collecteur de la 5.1.** Lecture de l'essai et de `build_collected()`. Choix : réutiliser l'essai entier
   (topologie, sondes, collecteur, gestion) avec un crochet, plutôt que d'écrire un second collecteur.
2. **Le collecteur continu dans la VM.** Il construit chaque fenêtre à sa fermeture. Premières fenêtres saines
   contrôlées par le modèle sur le poste.
3. **Une première panne SW-SEC** injectée à la main pour voir l'effet d'une injection en cours de fenêtre.
4. **Le serveur direct** : flux SSH, diagnostic, chien de garde, Server-Sent Events, mesure des horloges.
5. **Le mode « Direct · VM » du visualiseur.**
6. **Le script de parcours, joué deux fois.**
7. **Tests, compte rendu.**

## Difficultés rencontrées

- **Le fichier gelé.** Pour construire une fenêtre à la fois, j'ai d'abord découpé `build_collected()` en une
  fonction par fenêtre. Ce fichier fait partie du manifeste du gel `8fa3958` : `Diagnostician()` a refusé de se
  charger (« artefacts ou code modifiés depuis le gel »). J'ai remis le fichier à l'identique. La fonction est
  maintenant appelée telle quelle, sur un petit dossier qui a la forme d'un essai et ne contient que la fenêtre et
  les lignes reçues autour.
- **Les fenêtres à cheval.** Une panne injectée en cours de fenêtre donne une fenêtre mi-saine, mi-en panne. Le
  modèle n'en a pas vu à l'entraînement, où la panne couvrait toute la fenêtre. Ces fenêtres alertent bien, mais avec
  une cause fausse en tête (flux vidéo, ACL, pertes). Je ne l'ai pas corrigé : le modèle est figé, et c'est la
  situation réelle. L'écran l'a montré, et le délai de la bonne cause est donné à part.
- **Un interblocage** dans le serveur : `snapshot()` et `report()` appelaient `evaluate()` en tenant le verrou. Le
  serveur ne répondait plus. Corrigé avec un verrou réentrant et un calcul hors verrou.
- **Les captures.** Edge sans fenêtre ne termine jamais une page qui garde une connexion SSE ouverte. Avec un délai
  fixe, il capturait avant l'arrivée des données. En mode capture (`capture=1`), la page lit l'état une fois au lieu
  du flux et n'envoie pas d'heure d'affichage, puisque son horloge est virtuelle. Les délais viennent du navigateur du
  poste, pas des captures. Les captures du premier parcours étaient donc vides ; le second parcours a été joué pour
  elles.
- **La VM a été éteinte en cours de travail.** Les espaces réseau ont disparu avec le redémarrage ; le collecteur
  remonte tout à son lancement (`--demarrer`), sans reste à nettoyer.

## Limites

- **Fenêtre manquante simulée.** Le collecteur la construit mais ne la publie pas. Une vraie perte (disque plein,
  plantage du constructeur) produirait le même trou dans le flux, mais n'a pas été provoquée.
- **Flux arrêté simulé.** On arrête la publication (fenêtres et battements). La coupure de la connexion SSH est gérée
  (état interrompu immédiat, reconnexion toutes les 2 s) et testée hors VM, mais pas provoquée pendant le parcours.
- **Liste des fenêtres manquantes.** Elle porte sur toute la session du serveur : les captures du second parcours
  citent aussi celles du premier (22, 24).
- **Une seule panne en direct** : l'arrêt de SW-SEC. Les autres scénarios du catalogue passent par la même commande
  (`--scenario` du collecteur), mais n'ont pas été joués en direct.

## Durée réelle

De la demande à ce compte rendu : de 14 h 54 à 15 h 31, soit 37 min, dont 6 min de VM éteinte (15 h 09 à 15 h 15).
Les deux parcours de vérification ont duré 3 min 18 s et 3 min 15 s.

## Fichiers

| Fichier | Rôle |
|---|---|
| [`scripts/live_vm_7_2.py`](../../scripts/live_vm_7_2.py) | Collecteur continu dans la VM (root) ; commandes de l'opérateur |
| [`scripts/live_server_7_2.py`](../../scripts/live_server_7_2.py) | Serveur direct : flux SSH, diagnostic, fraîcheur, SSE ; déploiement, démarrage, commandes |
| [`scripts/enterprise_campaign.py`](../../scripts/enterprise_campaign.py) | Crochet `live` de l'essai (sans lui, trois fenêtres comme avant) |
| [`scripts/check_7_2.py`](../../scripts/check_7_2.py) | Parcours de bout en bout, captures, délais |
| [`viewer/enterprise/app.js`](../../viewer/enterprise/app.js), [`diagnostic.js`](../../viewer/enterprise/diagnostic.js), [`style.css`](../../viewer/enterprise/style.css), [`index.html`](../../viewer/enterprise/index.html) | Mode « Direct · VM » |
| [`tests/test_live_7_2.py`](../../tests/test_live_7_2.py), [`tests/js/enterprise_live.test.js`](../../tests/js/enterprise_live.test.js) | 19 tests Python, 4 tests JS |
| [`data/results/enterprise_7_2/`](../../data/results/enterprise_7_2/) | Mesures des deux parcours |
| `viewer/enterprise/screens/31_*.png` à `38_*.png` | Captures du second parcours |
