# Alertes persistantes en direct : investigation (DT-06.A)

Investigation des alertes observées dans la session en direct du 13/12/2026, de 20:27 à 21:46 UTC, appelée ci-dessous session A. Deux autres sessions sur la VM réelle ont servi à reproduire puis à vérifier le phénomène.

**Conclusion.**
- **Les alertes persistantes ont une cause démontrée dans le collecteur en direct, pas dans le modèle.** La caméra émulée CAM-ENTREE s'arrête d'elle-même après 4 000 images. Cette limite a été prévue pour les essais de campagne, qui durent environ une minute ; le collecteur continu la réutilise telle quelle.
  - Le flux vidéo s'est donc réellement arrêté, et le modèle l'a détecté.
  - Sa première hypothèse est la panne du catalogue dont le mécanisme est exactement celui-là : « arrêt de l'émetteur d'images de la caméra ».
  - La correction, limitée au mode direct, a été vérifiée sur la VM.
- **Les alertes isolées relèvent d'une autre explication.** Elles sont marginales (score de 1 à 3 fois le seuil), et toutes les sondes de service restent bonnes pendant ces fenêtres.
  - Elles coïncident avec une baisse périodique et quantifiée du trafic sur le port d'IOT-GW. Le direct présente un écart de distribution par rapport aux données d'entraînement.
  - C'est une limite du modèle sur des données du direct. Elle est documentée, sans correction.

## 1. Sources et méthode

- **Preuves.**
  - `dt05_review/evidence_live_20261213/`. Les 12 empreintes de `SHA256SUMS` ont été vérifiées avant exploitation.
  - Session de référence de 2 h 10 : `session_longue/`.
  - Session corrigée avec trois cycles : `cycles/`.
- **Reproduction des diagnostics** avec `scripts/analyse_live_dt06.py`, en lecture seule.
  - Chaque fenêtre archivée (`sml_72/direct/flux.jsonl`, entrée exacte du contrat) repasse dans le même `Diagnostician` que le serveur. Les empreintes des artefacts et du code figé sont vérifiées au chargement.
  - Environnement des artefacts : Python 3.13.2, numpy 2.2.3, scikit-learn 1.9.0, joblib 1.5.3, avec les avertissements traités comme des erreurs.
  - Le script calcule pour chaque fenêtre :
    - le score de détection et sa marge au seuil ;
    - le Top-3 et ses scores ;
    - les mesures indisponibles et l'état observé de chaque flux d'usage ;
    - la contribution de chaque variable au score de détection (valeur standardisée × coefficient de la régression logistique).
- **Fidélité de la reproduction** : verdict et première cause identiques à ceux enregistrés par le serveur pour 289/289 fenêtres de la session A et 489/489 de la session de référence.
- **Contrôles indépendants pendant les nouvelles sessions** (`scripts/controle_session_dt06.py`, toutes les 5 min, en lecture seule, par SSH) :
  - processus des services émulés ;
  - dernière image du journal de la caméra ;
  - images stockées par le NVR ;
  - charge, mémoire, disque, nombre de processus et de namespaces.

## 2. Session A : faits observés

| Période | Fenêtres | Alertes | Mesures indisponibles | Flux en échec | Score (médiane) |
|---|---|---|---|---|---|
| 1. Sans alerte (1–8, 30–63) | 42 | 0 | 0 | aucun | 0,0005 |
| (cycle SW-SEC de l'opérateur, 9–29) | 21 | 16 | 0 | — | — |
| 2. Alertes isolées (64–137) | 74 | 12 | 0 | aucun | 0,0005 |
| 3. Alerte persistante (138–296) | 159 | 159 | 0 | CONSULTATION:PC-SEC sur 154 | 1,0 |

Seuil figé : 0,001641. Les 296 fenêtres ont toutes été publiées, sans fenêtre manquante, refusée ou perdue.

**Alertes isolées** : fenêtres 64–65, 88–93 et 118–121.
- Scores de 0,0017 à 0,0039, soit de 1,0 à 2,4 fois le seuil.
- Première hypothèse dans tous les cas : NAT SRV-INFRA sur R-EDGE, avec un score de localisation faible (0,39–0,40).
- Variables qui montent le plus le score par rapport aux fenêtres saines voisines :
  - âge de l'image consultée par PC-SEC : 0,46 s contre 0,20 s ;
  - trafic plus faible sur le port d'IOT-GW (`siot-p1`) et sur l'uplink de SW-IOT.

**Basculement en alerte persistante**, dans l'ordre :
1. Fenêtres 138–140 : alertes marginales du même type (0,003–0,005, NAT en tête).
2. **21:04:38.135** : la caméra produit sa 4 000ᵉ et dernière image, envoyée et accusée par le NVR (`statut_http` 201).
3. Fenêtre 141 : 25 images au lieu de 32.
4. À partir de la fenêtre 142 : 0 image produite et 0 enregistrée. L'âge de la dernière image consultée par PC-SEC croît de 16 s par fenêtre, jusqu'à 2 469 s à la fin. Le flux de consultation passe en échec ; le score atteint 0,9999 puis 1.
5. Journal de la caméra : 4 000 `image_produite`, 3 901 `image_envoyee` et 99 `echec_envoi`. Les 99 échecs tombent pendant l'injection SW-SEC de l'opérateur, ce qui est attendu.

**Première hypothèse dans la période 3** (fenêtres 143 et suivantes) :
- flux vidéo de CAM-ENTREE en tête 118 fois, ACL 81→80 de DSW-1 36 fois ;
- 35 changements d'hypothèse principale ;
- les deux causes restent toujours aux deux premiers rangs ;
- écart entre les deux scores : médiane 0,019, minimum 0,0008. Le score de l'ACL est constant (0,8267) et celui du flux vidéo oscille entre 0,826 et 0,86 ;
- ce qui fait passer l'ACL devant : de petites variations du trafic de fond (uplink de SW-SRV, liens WAN et bordure, activité totale) ;
- cette paire ne fait pas partie des 14 paires indiscernables déclarées.

**Ressources de la VM à l'arrêt** :
- mémoire 2,2 Go sur 15,4, aucun swap ;
- `/tmp` à 2 % ;
- horloge synchronisée NTP (décalage 0,8 ms) ;
- aucun OOM ni segfault dans `dmesg` et le journal système ;
- pas de processus accumulés.

## 3. Cause des alertes persistantes : démontrée

- `scripts/enterprise_campaign.py` lance la caméra avec `cam_camera.py … CAM-ENTREE 4000 0.5`. `CAMERA_CODE` émet ensuite `for seq in range(1, COUNT + 1)` et s'arrête.
- **Campagne** : un essai dure trois fenêtres et n'atteint jamais 4 000 images.
- **Direct** : `live_vm_7_2.py` réutilise `essai()` pour une durée indéfinie, donc la caméra s'arrête au bout de 4 000 intervalles.
- **Le catalogue décrit précisément cet arrêt.** `F-SVC-CAM-ENTREE-flux_vidéo` correspond à « flux vidéo arrêté, caméra allumée », avec le mécanisme « arrêt de l'émetteur d'images de la caméra (espace smi-cam) ».
  - Le modèle a donc détecté une panne réelle, non injectée par l'opérateur.
  - Il l'a placée en tête dans 77 % des fenêtres et en deuxième position dans les autres, derrière une ACL presque à égalité.
  - **Ces alertes ne sont pas des faux positifs.**

### Reproduction (session de référence, 22:20 → 00:31, sans injection, collecteur inchangé)

- **Prédiction et résultat.**
  - Prédiction écrite avant l'événement (`session_longue/PREDICTION.md`) : arrêt de la caméra après 4 000 images, puis alerte persistante.
  - Résultat : image 4 000 à **22:53:52.107**, puis plus aucune image.
  - **L'heure prédite (22:58:10 ± 30 s) était fausse.** J'avais repris l'intervalle effectif de la session A (0,565 s), allongé par les 99 envois en échec pendant l'injection (délai d'attente de 5 s).
  - Sans injection, l'intervalle vaut exactement 0,500 s (2 000,2 s pour 3 999 intervalles). Le mécanisme est confirmé ; l'heure est expliquée après coup.
- **Fenêtres.**
  - 489 fenêtres attendues sur 2 h 10, 489 reçues, aucune manquante.
  - Reproduction identique au serveur pour 489/489.
- **Avant l'arrêt** (124 fenêtres) : 22 alertes marginales, tous les flux en état normal, aucune mesure indisponible.
- **Après l'arrêt** (364 fenêtres) : 364 alertes, consultation en échec dans toutes. Flux vidéo de CAM-ENTREE en tête 289 fois, ACL 81→80 75 fois.
- **Contrôles indépendants** (20 contrôles) :
  - les processus de la caméra, du NVR, de la consultation et du contrôleur IoT sont présents ;
  - le journal de la caméra s'arrête à la séquence 4 000 ;
  - le processus de la caméra a disparu après 22:53 ;
  - mémoire, disque et processus sont stables.
- **Arrêt propre** : 0 namespace, 0 bridge OVS, 0 veth.

### Correction minimale

`scripts/enterprise_campaign.py` :
- `camera_images(live)` vaut 4 000 en campagne (protocole inchangé) et 10 000 000 en direct, soit environ 58 jours à 0,5 s.
- Ni le modèle, ni le seuil, ni les données, ni le contrat ne changent. Le fichier ne fait pas partie du code figé du manifeste.
- Test : `tests/test_live_camera_dt06.py`.

### Vérification sur la VM (session corrigée)

*Résultats à la section 6.*

## 4. Alertes isolées : faits, hypothèses, limites

**Faits**
- Session A : 12 fenêtres d'alerte sur 74 dans la période 2. Session de référence : 22 sur 124 avant l'arrêt de la caméra.
- Dans toutes ces fenêtres :
  - les sondes de service sont bonnes (paiement, vidéo, consultation, parking, Wi-Fi) ;
  - aucune mesure n'est indisponible ;
  - le score dépasse à peine le seuil (1,0 à 3,0 fois).
  - Elles ne correspondent à aucune défaillance de service observable.
- Elles arrivent par **salves régulières**. Dans la session de référence : à partir des fenêtres 2, 37, 73 et 108, soit toutes les 35 à 36 fenêtres (9,3–9,6 min), pendant 4 à 7 fenêtres.
- Pendant chaque salve, le port d'IOT-GW sur SW-IOT compte **exactement 88 paquets reçus / 51 émis** au lieu de 123–143 / 72–84. Le trafic baisse d'autant sur l'uplink de SW-IOT et la SVI 70 de DSW-1.
- Les mesures du parking (commande, 8 rapports, contrôleur) et les journaux expédiés au collecteur restent **identiques** pendant ces salves.
- **Écart avec l'entraînement** (fenêtres saines de la partie d'entraînement, 405 fenêtres) :

| | Entraînement | Direct (session A, 30–137) |
|---|---|---|
| Score de détection, médiane | 0,00021 | 0,00056 |
| Part des fenêtres saines au-dessus du seuil | 0,74 % | 11,1 % |
| Paquets reçus sur `siot-p1` ≤ 93 | 0,74 % des fenêtres | 17 % des fenêtres (salves) |
| Accusé vidéo médian | 0,005 s | 0,001 s |
| Activité relative des bornes Wi-Fi visiteurs | 0,98 | 1,10 |

- Dans chaque fenêtre du direct, l'accusé vidéo plus rapide ajoute à lui seul +0,41 au logit de détection.

**Hypothèses (non démontrées)**
- **La baisse périodique du trafic sur le port d'IOT-GW** vient probablement d'un mécanisme périodique du réseau émulé (par exemple l'apprentissage et le vieillissement des adresses dans les switches Open vSwitch, ou un rafraîchissement de voisinage).
  - Elle ne touche que le trafic non applicatif, puisque toutes les mesures du parking sont identiques.
  - Un essai de campagne ne dure qu'environ une minute ; il ne capte ce cycle que rarement, ce qui est cohérent avec les 0,74 % de l'entraînement.
- **Le seuil très bas**, choisi pour au plus 1 % de fausses alertes sur l'entraînement, rend le détecteur sensible à ce décalage de distribution entre la campagne et le direct.

**Limite documentée, sans correction.** Relever le seuil, filtrer ces fenêtres ou réentraîner est exclu (§7 du cahier DT-06). Comprendre la baisse de trafic sur le port d'IOT-GW est une piste pour un travail ultérieur. Elle ne change pas les résultats figés sur les tests A et B.

## 5. Autres points examinés

- **Chemin CAM-ENTREE → SW-SEC → DSW-1 → SW-SRV → NVR.**
  - Avant l'arrêt : 32 images produites, 32 accusées, 32 enregistrées par fenêtre, accusé médian 1 ms.
  - Après l'arrêt : 0 partout, sans échec d'envoi. Rien n'est envoyé, donc rien ne peut échouer.
- **Sondes inter-VLAN 81 → 80.** La consultation par PC-SEC réussit techniquement ; c'est l'âge de l'image qui la rend en échec. Les compteurs ACL de DSW-1 ne montrent aucun refus.
- **Disponibilité.** Aucune mesure indisponible dans les 296 + 489 fenêtres.
- **Collecte expérimentale et collecte en direct.** Même construction des entrées (`build_collected`, code figé). Les différences relevées :
  - la durée de vie de la topologie : 1 minute contre des heures (cause de l'arrêt de la caméra, et probablement des salves) ;
  - l'absence de réinitialisation entre fenêtres.
- **Processus, fichiers temporaires, ressources.** Rien d'accumulé : nombre de processus stable (390–411), `vues/` vidé après chaque fenêtre, `/tmp` à 2 %, mémoire stable.

## 6. Session corrigée et cycles de panne

*Complété après la session ; voir plus bas.*
