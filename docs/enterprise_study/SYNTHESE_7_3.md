# Phase 7.3 : la démonstration complète, depuis un démarrage à froid

Synthèse pour le compte rendu.
- Script de présentation : [`DEMO_7_3.md`](DEMO_7_3.md).
- Fonctionnement du direct : [`LIVE_7_2.md`](LIVE_7_2.md).
- Chiffres : [`data/results/enterprise_7_3/`](../../data/results/enterprise_7_3/).

Le modèle, le seuil (0,001641) et les 14 paires du gel `8fa3958` n'ont pas changé.

## Ce qui a été joué

La démonstration a été jouée deux fois en entier, chaque fois depuis un démarrage à froid : aucun espace réseau ni
collecteur dans la VM, aucun serveur sur le poste. Les commandes sont celles de la présentation :

```powershell
python scripts/live_server_7_2.py --deployer --demarrer          # terminal 1
python scripts/live_server_7_2.py commande panne                 # terminal 2, puis retablir, suspendre, reprendre
```

Le navigateur est ouvert sur `#vue=duo&direct=1`. [`check_7_3.py`](../../scripts/check_7_3.py) envoie les commandes
de l'opérateur, suit l'état de l'écran toutes les 0,25 s, prend les captures et relève les délais.

| | Parcours A | Parcours B (captures) |
|---|---|---|
| Panne injectée | 0,1 s après l'ouverture d'une fenêtre | 8,2 s après l'ouverture d'une fenêtre |
| Fichier | [`demo_a_froid.json`](../../data/results/enterprise_7_3/demo_a_froid.json) | [`demo.json`](../../data/results/enterprise_7_3/demo.json), [`delais_serveur.json`](../../data/results/enterprise_7_3/delais_serveur.json) |

## Le parcours dans les deux vues (parcours B)

| Moment | Bâtiment 3D | Réseau 2D |
|---|---|---|
| **Sain** (fenêtre 2) | ![](../../viewer/enterprise/screens/41_demo_sain_3d.png) | ![](../../viewer/enterprise/screens/41_demo_sain_2d.png) |
| **Première alerte** (fenêtre 4, à cheval sur la panne) : alerte, mais cause en tête fausse (NAT de R-EDGE) ; SW-SEC déjà signalé sans mesure | ![](../../viewer/enterprise/screens/42_demo_premiere_alerte_3d.png) | ![](../../viewer/enterprise/screens/42_demo_premiere_alerte_2d.png) |
| **SW-SEC en tête** (fenêtres 5 et 6, entièrement en panne) : « Switch SW-SEC éteint » 0,9966, câble UP1-SW-SEC 2ᵉ, SW-SEC marqué « 1·3 » | ![](../../viewer/enterprise/screens/43_demo_sw_sec_en_tete_3d.png) | ![](../../viewer/enterprise/screens/43_demo_sw_sec_en_tete_2d.png) |
| **Retour à la normale** (fenêtre 8) | ![](../../viewer/enterprise/screens/44_demo_retour_normal_3d.png) | ![](../../viewer/enterprise/screens/44_demo_retour_normal_2d.png) |

Les deux captures d'un même moment sont prises l'une après l'autre (environ 6 s chacune). Celle de la 2D de « SW-SEC
en tête » tombe sur la fenêtre 6, qui donne le même classement que la 5.

## Interruption du flux et reprise

| Flux interrompu | Battements revenus : données périmées | Nouvelle fenêtre valide : à jour |
|---|---|---|
| ![](../../viewer/enterprise/screens/45_demo_flux_interrompu.png) | ![](../../viewer/enterprise/screens/46_demo_reprise_perime.png) | ![](../../viewer/enterprise/screens/47_demo_a_jour.png) |

Dans les deux parcours :
1. **`suspendre` :** « FLUX INTERROMPU » 3 s (A) et 4 s (B) plus tard. Le dernier diagnostic reste estompé, marqué
   « dernier état connu, plus garanti ».
2. **`reprendre` :** les battements reviennent en 1 à 2 s, et l'écran passe à « DONNÉES PÉRIMÉES », pas à « À JOUR ».
3. **Première fenêtre complète :** « À JOUR », 14 s (A) et 15 s (B) plus tard. Les fenêtres fermées pendant
   l'interruption (n° 9 et 10) sont signalées manquantes.

L'interface ne s'est donc remise à jour qu'à la réception d'une fenêtre valide. Les tests du serveur vérifient aussi
que le temps seul ne change ni l'état ni le diagnostic affiché.

## Délai d'alerte et délai de localisation

Ce sont deux délais différents. Ils sont mesurés depuis l'heure où la panne est appliquée dans la VM jusqu'à l'heure où
le navigateur a dessiné la fenêtre, les heures de la VM étant corrigées du décalage d'horloge mesuré.
- **Délai d'alerte :** jusqu'à la première fenêtre en alerte, quelle que soit la cause en tête.
- **Délai de localisation :** jusqu'à la première fenêtre qui place « Switch SW-SEC éteint » en tête.

| Parcours | Panne après l'ouverture de la fenêtre | Délai d'alerte | Délai de localisation | Retour à la normale affiché |
|---|---|---|---|---|
| 7.3 A (à froid) | 0,1 s | **17,6 s** (SW-SEC déjà en tête) | **17,6 s** | 30,3 s |
| 7.3 B (à froid) | 8,2 s | **10,1 s** (cause en tête : NAT de R-EDGE) | **26,3 s** | 27,1 s |
| 7.2, parcours 1 | 3,9 s | 13,5 s (flux vidéo de CAM-ENTREE) | 29,5 s | 31,2 s |
| 7.2, parcours 2 | 3,5 s | 14,0 s (flux vidéo de CAM-ENTREE) | 29,9 s | 30,9 s |

Une fenêtre de 16 s n'est diagnostiquée qu'à sa fermeture, ce qui explique les deux délais.
- **Alerte :** elle vient avec la fenêtre qui contient la panne. Délai ≈ temps restant dans cette fenêtre + environ
  1,5 s de publication et d'affichage. Il va d'environ 1,5 s (panne juste avant la fermeture) à environ 17,5 s (panne
  juste après l'ouverture).
- **Localisation :** la fenêtre qui contient la panne est à moitié saine. Le modèle n'a vu à l'entraînement que des
  fenêtres entièrement en panne : il alerte, mais classe en tête une autre cause (NAT, flux vidéo). La bonne cause
  arrive avec la fenêtre suivante, entièrement en panne, soit 16 s de plus. Le délai de localisation va donc d'environ
  17,5 s à environ 33,5 s.
- **Cas où les deux délais sont égaux :** une panne qui tombe juste à l'ouverture d'une fenêtre (parcours A) remplit
  toute la première fenêtre. Alerte et localisation arrivent alors ensemble.
- **Retour à la normale :** même raisonnement. La fenêtre qui contient le rétablissement alerte encore, la suivante est
  saine (27 à 31 s).

## Temps de démarrage et de mise à jour

| | Parcours A | Parcours B |
|---|---|---|
| Commande lancée → page servie | < 1 s (modèle chargé en 0,3 à 0,7 s, avant la VM) | < 1 s |
| Copie des scripts et lancement du collecteur dans la VM | une dizaine de secondes | une dizaine de secondes |
| Mise en place de la topologie dans la VM | 29,5 s | 16,2 s |
| Commande lancée → première fenêtre affichée | environ 55 s | environ 40 s |

**Fermeture d'une fenêtre → diagnostic prêt et poussé au navigateur** (25 fenêtres du parcours B et de la suite,
mesuré par le serveur) : 1,61 s en médiane, 2,91 s au plus. Ce délai comprend :
- la grâce de 1 s du collecteur ;
- 1,3 s de construction et de publication en tout ;
- 6 à 57 ms de SSH ;
- 0,07 à 0,41 s d'inférence.

**Dessin dans le navigateur.** Avec la page au premier plan, il prend 15 ms en médiane (88 ms au 95ᵉ centile,
mesuré en 7.2), soit 1,38 s de la fermeture à l'écran. Pendant les répétitions 7.3, le navigateur de l'app de
développement n'était pas regardé : il retarde alors le rendu des pages, et l'heure d'affichage relevée allait de
0,6 à 6,8 s après le diagnostic. Ces valeurs ne représentent pas la présentation, où la page est à l'écran ; les
délais du tableau précédent en contiennent une partie (environ 1 s).

## Solution de secours : la VM indisponible

[`check_7_3.py --secours`](../../scripts/check_7_3.py) lance la même commande de présentation avec une VM injoignable
(adresse de documentation 192.0.2.1). Résultat : [`secours.json`](../../data/results/enterprise_7_3/secours.json).

- Le serveur démarre quand même : environ 5 à 12 s, imports compris. Il réessaie de joindre la VM toutes les 5 s.
- L'écran direct indique « FLUX INTERROMPU » et propose le bouton « Passer au rejeu (touche D) ».
- Le rejeu de la 7.1 répond depuis le même processus : la fenêtre 2 du parcours donne « SW-SEC éteint » en tête.
- Sans SSH du tout : `python scripts/replay_server_7_1.py`.

| VM injoignable | Rejeu de secours |
|---|---|
| ![](../../viewer/enterprise/screens/48_secours_vm_indisponible.png) | ![](../../viewer/enterprise/screens/49_secours_rejeu.png) |

## Ce que la répétition a corrigé

1. **« FLUX INTERROMPU » à tort au démarrage.** Pendant les 20 s où la VM monte sa topologie, aucune ligne n'arrive.
   L'écran affiche maintenant « EN ATTENTE » tant que la connexion SSH est établie et qu'aucune ligne n'est encore
   arrivée.
2. **Page bloquée tant que la VM n'était pas prête.** Le serveur n'écoutait qu'après le déploiement SSH, et un `ssh`
   lancé sans console pouvait attendre son entrée standard. Désormais, le serveur web démarre d'abord, le déploiement
   se fait en arrière-plan, et l'entrée standard de `ssh` et `scp` est fermée.
3. **Relance juste après un arrêt.** La mise en place de la VM a échoué une fois : `ip link add` a dépassé 20 s
   pendant que le noyau supprimait encore les espaces réseau du parcours précédent. Elle est maintenant reprise jusqu'à
   3 fois, à 20 s d'intervalle, tant qu'aucune fenêtre n'est sortie.
4. **VM injoignable.** L'écran oscillait entre « en attente » et « interrompu » pendant les tentatives SSH. Le flux
   n'est plus ouvert sans réponse SSH : l'écran reste « interrompu ».
5. **Ancienne fenêtre conservée.** Une page restée ouverte gardait la dernière fenêtre d'un serveur arrêté. Elle
   l'oublie maintenant quand un nouveau serveur n'a encore rien reçu.
6. **Heure d'affichage.** Elle est prise dans le rappel de rendu, et non plus après un minuteur, que le navigateur
   peut retarder.

## Points de vigilance pour la présentation

- Laisser environ 1 min entre un `arreter` et une nouvelle démonstration, ou compter sur la reprise automatique.
- **Fausse alerte isolée.** Pendant la marche continue de la 7.2, une fenêtre saine (n° 54) a donné une alerte isolée
  (score 0,0021, juste au-dessus du seuil). C'est cohérent avec les 3 fausses alertes sur 325 du test A. Si elle
  apparaît pendant la démonstration, la fenêtre suivante revient au vert.
- La cause en tête de la première fenêtre en alerte peut être fausse ; c'est attendu et expliqué plus haut.

## Durée

Phase 7.3 : de 16 h 30 à 17 h 05, soit environ 35 min, dont 4 démarrages à froid (2 interrompus par les défauts
corrigés plus haut, 2 complets) et la vérification du secours.
