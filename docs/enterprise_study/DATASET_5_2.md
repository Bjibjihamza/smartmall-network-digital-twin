# Phase 5.2 — campagne complète et dataset Enterprise

La campagne a exécuté les 522 essais de [`phase5_plan/plan.json`](phase5_plan/plan.json), validé en 5.1
([`PREPRODUCTION_5_1.md`](PREPRODUCTION_5_1.md)), avec les deux niveaux d'activité et les partitions figées. Le
dataset est dans [`data/datasets/enterprise_5_2/`](../../data/datasets/enterprise_5_2/).

## 1. Résumé

| | |
|---|---|
| Lancement | dimanche 6 décembre 2026, 16 h 21 min 27 s, heure du Maroc (UTC+0 depuis le 20 septembre 2026) |
| Fin estimée au lancement | lundi 7 décembre vers 02 h 47 (522 × 72 s) |
| Fin réelle | lundi 7 décembre 2026, 02 h 51 min 07 s |
| **Durée réelle** | **10 h 29 min 40 s** (37 780 s), sans interruption ni reprise |
| Essais | 522 prévus, 522 validés, 523 tentatives (1 échec relancé), 0 abandon |
| Fenêtres | 1 566 attendues, 1 566 présentes (642 saines, 462 en panne, 462 rétablies) |
| Événements mal classés | 0 sur 382 774 événements et 249 384 sondages rattachés à une fenêtre |
| Événements livrés en retard reclassés ailleurs | 0 sur 1 713 livrés en retard |
| Écarts d'ordre injection → mesures → rétablissement | 0 |
| Marqueurs d'injection | 0 dans les entrées, 0 dans le flux brut |
| Partitions | identiques au plan, aucun essai partagé, aucune cible réservée hors du test B |
| Fenêtres rétablies où la panne persiste | **6 sur 462**, conservées et signalées (§5) |

Verdict de qualité : le dataset est complet, rattaché au bon moment, sans donnée manquante inattendue, sans
marqueur et fidèle aux partitions. Une seule réserve : les 6 fenêtres rétablies du §5, à ne pas prendre comme
fenêtres saines.

## 2. Références de version

| Objet | Référence |
|---|---|
| Lanceur, entrées, plan (figés) | commit `f50c2a5` |
| Copie exécutée dans la VM | commit `0d225b6` (ajoute `scripts/run_campaign.py`), octet pour octet identique à `f50c2a5` pour les fichiers figés |
| `scripts/enterprise_campaign.py` | sha256 `8eae5b02a671ed92673b2cfe0f4eb0862aa84cef588ce4ad61c92c0ae541c49b` |
| `scripts/enterprise_diagnostic_inputs.py` à la campagne | sha256 `6c9f03a9a421639d5ebd4e2836774bfd843323b289fc311a7ced22e8d2d59051` |
| `docs/enterprise_study/phase5_plan/plan.json` | sha256 `b2d842413d60cea370a40963b4cf1e0b06d682e189c9408c882f987eaf20b00d` (inchangé après la campagne) |
| Constructeur du dataset | `scripts/dataset_5_2.py`, commit de ce rapport |

Le lanceur de campagne enregistre les empreintes des fichiers figés au lancement (`campagne/manifeste.json`) et
refuse de reprendre si l'une d'elles change. Après la campagne, `enterprise_diagnostic_inputs.py` n'a changé que
sur un point : le modèle de disponibilité noté dans la vérité terrain (§6). Les entrées n'en dépendent pas.
Le plan figé est inchangé : `plan_phase5.py --check` répond « up to date ».

## 3. Contenu du dataset

| Fichier | Contenu |
|---|---|
| `entrees.jsonl.gz` | une ligne par fenêtre (1 566) : identifiants hachés de l'essai et de la fenêtre, durée, masque de disponibilité, mesures (format de [`FAULT_PROTOCOL_4_4.md`](FAULT_PROTOCOL_4_4.md) §1). Aucune étiquette. |
| `verite.jsonl.gz` | la vérité terrain des mêmes fenêtres, dans le même ordre : essai du plan, partie, profil, étiquette (`sain`, `panne`, `retabli`), scénario, disponibilité du modèle et écarts avec la mesure, `retablissement_effectif` pour les fenêtres rétablies |
| `essais.jsonl` | une ligne par essai du plan : rang, partie, profil, dossier, nombre de tentatives, début, durée |
| `evaluation.json.gz` | détection et localisation par le modèle a priori de 4.4, pour chaque fenêtre (§7) |
| `qualite.json` | le rapport de qualité calculé (§4 à §6) |
| `campagne/` | `etat.jsonl` (chaque tentative, valide ou non), `manifeste.json`, `fin.json` |
| `brut/` | une archive `.tar.xz` déterministe par essai (collecte reçue, mesures locales, vérité terrain, commandes), et `brut/echecs/` pour la tentative en échec |

Taille : 34,6 Mo, dont 33,5 Mo d'archives brutes. Reconstruire le dataset depuis les archives donne des fichiers
identiques octet pour octet :

```
python scripts/dataset_5_2.py restore <dossier>/campagne
python scripts/dataset_5_2.py build   <dossier>/campagne --out <sortie>
```

Avant l'archivage, le chemin du dossier personnel de la VM a été remplacé par `~/` dans les fichiers
`commandes.json`, qui contiennent les arguments des commandes. Aucune mesure n'est touchée.

## 4. Contrôles de qualité

### Fenêtres et partitions

| Profil | Entraînement, pannes | Entraînement, sains | Test A, pannes | Test A, sains | Test B, pannes |
|---|---:|---:|---:|---:|---:|
| T1 (bas) | 138 | 22 | 69 | 9 | 24 |
| T2 (haut) | 138 | 21 | 69 | 8 | 24 |

Ces comptes sont identiques à `plan.json`. Chaque essai a exactement trois fenêtres, toutes dans sa partie.
Aucun identifiant de fenêtre n'est en double. La partie et le profil de chaque fenêtre sont ceux du plan. Les cinq
cibles réservées (ACC-AP-GUEST-A, AP-GUEST-A, SRV-APP, SW-SRV, UP1-SW-ADM) n'apparaissent qu'en test B.

### Rattachement temporel

| | Nombre |
|---|---:|
| Événements reçus avec horodatage | 454 921 |
| dans une fenêtre | 382 774 |
| hors fenêtre (mise en place, transitions, démontage) | 72 110 |
| à cheval sur un bord (seconde syslog coupée, jamais comptés) | 37 |
| livrés en retard (après la fin de la fenêtre plus 1 s) | 1 713 |
| livrés en retard et reclassés ailleurs | **0** |
| **mal classés** | **0** |
| Sondages de gestion reçus / rattachés / à cheval (écartés) | 322 183 / 249 384 / 211 |
| Durée des fenêtres (horloge monotone) | 16,00 à 16,10 s |
| Dérive de l'horloge murale par rapport à l'horloge monotone | 0,4 ms au plus |
| Écarts d'ordre injection → mesures → rétablissement | 0 |

### Données manquantes

- Aucune fenêtre saine n'a de source indisponible.
- Aucune mesure n'est absente quand sa source est marquée disponible.
- Les sources indisponibles des fenêtres en panne sont celles que la panne coupe du collecteur. Par source, sur
  462 fenêtres en panne : U-WIFI-V 114 ; U-PAY, U-VID, U-CONS, U-PARK-CMD, U-PARK-RAP, S-IOTGW et U-WIFI-P 84
  chacune ; S-NVR 66 ; S-DHCP et S-INTRANET 24 ; CNT-NAT, CNT-ACL et S-RELAIS 6 (leur équipement est éteint).
- Disponibilité réelle et modèle concordent dans les 1 566 fenêtres, après la correction du modèle du §6.

### Marqueurs

Aucune chaîne interdite (étiquette, nom de scénario, marqueur du lanceur) dans les 1 566 entrées. Aucun
marqueur dans le flux brut reçu pendant les fenêtres des 522 essais.

## 5. Fenêtres rétablies où la panne persiste

Dans les 6 essais de **F-NAT-R-EDGE-NAT_SRV-INFRA** (4 en entraînement, 2 en test A), la fenêtre rétablie (w03)
garde la panne. Le compteur NAT de 10.20.60.11 reste à 0 alors que la règle est remise, et le DNS externe du
personnel échoue encore. dnsmasq réutilise le même port source vers le DNS extérieur. Le routeur émulé garde
donc l'entrée de connexion non traduite créée pendant la panne, et cette entrée est rafraîchie à chaque requête.
Sur le routeur Cisco de référence, la traduction reprendrait dès le retour de la règle. Les trois autres
scénarios NAT retrouvent leur compteur dans w03.

Ces 6 fenêtres sont conservées avec `retablissement_effectif: false` et la raison mesurée dans
`verite.jsonl.gz`. Ce sont 6 des 7 « fausses alertes » du §7. Un entraînement ne doit pas les prendre comme
fenêtres saines. La correction dans le lanceur serait de vider les entrées de connexion de R-EDGE au
rétablissement d'une règle NAT. Elle demanderait de rejouer ces 6 essais avec un lanceur modifié, ce qui sort de
la version figée de cette campagne.

## 6. Échecs, relances et correction du modèle

| Essai | Tentative | Raison | Suite |
|---|---|---|---|
| F-BH-SW-SEC#5 (test A, T1) | 1, à 23 h 45 | à la mise en place, `ip link add mgmt-root` (lien de gestion) a dépassé 20 s : rc 1, aucune fenêtre ouverte, aucune injection | tentative 2 valide (102,8 s) ; la tentative en échec est dans `brut/echecs/` |

Aucun autre échec, aucune interruption de la campagne, aucun abandon.

Trois scénarios jamais joués avant cette campagne ont montré des écarts entre disponibilité réelle et modèle.
Ce sont des erreurs du modèle, pas de la collecte (les entrées utilisent la disponibilité mesurée) :

| Scénario | Mesuré | Modèle de 5.1 |
|---|---|---|
| F-VLAN-UP1-SW-SRV-VLAN_60 | aucune source hors de SW-SRV n'atteint le collecteur (VLAN 60) | tout disponible |
| F-VLAN-UP1-SW-SRV-VLAN_80 | la vidéo arrive (après DSW-1, elle passe en VLAN 60) | vidéo indisponible |
| F-CUT-ACC-SRV-INFRA | le visiteur, sans bail, ne peut rien envoyer | visiteur disponible |

Le modèle noté dans la vérité terrain applique désormais ces deux règles : après DSW-1, une source envoie ses
journaux en VLAN 60 ; le visiteur n'a pas de bail dès que le chemin vers le serveur DHCP est coupé (`v52=True`).
Le plan figé et le localiseur a priori gardent le modèle de 5.1, si bien que `plan.json` ne change pas.

## 7. Localiseur a priori (conservé tel quel)

Tous les essais valides sont dans le dataset, y compris ceux où le localiseur se trompe. La référence saine du
localiseur est prise dans les fenêtres saines de l'entraînement seulement.

| | T1 (bas) | T2 (haut) | Total |
|---|---:|---:|---:|
| Fenêtres en panne détectées | 228 / 231 | 231 / 231 | 459 / 462 |
| Alertes dans les fenêtres saines et rétablies | 3 / 555 | 4 / 549 | 7 / 1 104 |

- Les 3 fenêtres non détectées sont F-SVC-CAM-ENTREE flux vidéo au niveau bas (#2, #4, #6). L'unique consultation
  arrive avant que la dernière image ne vieillisse. Au niveau haut, les trois consultations la détectent.
- Sur les 7 alertes, 6 viennent des fenêtres rétablies du §5, où la panne persiste. La seule vraie fausse alerte
  est F-CUT-UP1-SW-SRV#2 w01 (flux vidéo dégradé dans une fenêtre saine) : 1 sur 1 098.

| Localisation | Entraînement | Test A | Test B | Total |
|---|---:|---:|---:|---:|
| Exacte | 62 | 31 | 18 | 111 |
| Groupe accepté (P2) | 8 | 4 | 0 | 12 |
| Plusieurs causes, dont la vraie | 96 | 46 | 21 | 163 |
| Vraie cause écartée | 110 | 57 | 9 | 176 |

Le localiseur écarte toujours la vraie cause pour 26 scénarios. Ce sont les mécanismes déjà relevés en 5.1
([`PREPRODUCTION_5_1.md`](PREPRODUCTION_5_1.md) §6) : silences en aval, Wi-Fi du personnel qui dépend du WAN,
refus immédiat d'un service arrêté, coupure côté WAN. S'y ajoutent les extinctions de SW-ADM, SW-WIFI et
SRV-INFRA, les SVI 60, 70 et 80, et les VLAN 60 et 80 de UP1-SW-SRV. Ces limites sont celles du modèle a priori,
pas des données.

## 8. Temps réel

| Mesure | Valeur |
|---|---:|
| Durée réelle de la campagne | 10 h 29 min 40 s |
| Somme des tentatives (avec contrôle de propreté) | 37 377,8 s |
| Par essai validé, moyenne (min – max) | 71,5 s (64,4 – 107,9) |
| Niveau T1 / T2, moyenne | 71,7 s / 71,3 s |
| Essais sains, moyenne | 67,9 s |
| Estimation du plan (522 × 72 s) | 10 h 26 min, écart de +4 min |

Les essais les plus longs (F-NAT-R-EDGE-NAT_VLAN_50#6 en 107,9 s, F-LOSS-UP1-SW-SRV#1 en 107,4 s,
F-BH-SW-SEC#5 en 103,7 s) le doivent à la mise en place, qui précède l'injection.

## 9. Reproduire

Dans la VM, depuis la copie du commit `0d225b6` :

```
sudo python3 scripts/run_campaign.py run  --out <dossier> --version 0d225b6   # lance ou reprend
sudo python3 scripts/run_campaign.py etat --out <dossier>                     # avancement
```

Hors de la VM :

```
python scripts/dataset_5_2.py build <dossier>/campagne --out data/datasets/enterprise_5_2
python -m unittest tests.test_campaign_5_2
```
