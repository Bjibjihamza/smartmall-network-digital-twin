# Phase 5.1 — préproduction de la campagne Enterprise

Point de départ : commit `2fe5649` et [`FAULT_PROTOCOL_4_4.md`](FAULT_PROTOCOL_4_4.md). Cette phase met en place la
collecte réelle dans la VM, exécute un petit lot d'essais sains et en panne, audite
[`phase5_plan/plan.json`](phase5_plan/plan.json) et rend un verdict sur la campagne complète (phase 5.2).

## 1. Verdict

**PRÊT pour la collecte complète**, avec le lanceur de ce commit (`scripts/enterprise_campaign.py`).

Dans le lot final (37 essais, 111 fenêtres), tous les indicateurs de collecte sont à zéro :

| Contrôle | Résultat du lot final |
|---|---|
| Essais terminés proprement (rc 0, VM propre après démontage) | 37 / 37 (essai 22 rejoué après correction, §5 E8) |
| Fenêtres en panne détectées | 33 / 33 |
| Fausses alertes (fenêtres saines et rétablies) | 0 / 78 |
| Écarts entre disponibilité réelle et disponibilité du modèle | 0 |
| Marqueurs d'injection dans les entrées exportées | 0 fenêtre |
| Marqueurs d'injection dans le flux brut reçu pendant les fenêtres | 0 essai |
| **Événements mal classés** (comptés dans une autre fenêtre que leur fenêtre d'origine) | **0** sur 27 288 événements et 17 640 sondages utilisés |
| Événements livrés en retard et reclassés dans une autre fenêtre | 0 sur 150 livrés en retard |
| Écarts d'ordre injection → mesures → rétablissement | 0 |
| Dérive de l'horloge murale par rapport à l'horloge monotone | 0,0 s (max sur 111 fenêtres) |
| Durée des fenêtres | 16,00 à 16,19 s, saines comme en panne |

La collecte complète prend 522 essais × 72 s ≈ **10,4 h** de VM (§7).

Ce qui reste ouvert ne bloque pas la collecte : le localisateur a priori de 4.4 écarte la vraie cause dans
13 des 33 fenêtres en panne. Ce sont des mécanismes que son modèle ne décrit pas encore (§6). Les données de la
campagne n'en dépendent pas : la vérité terrain vient de l'injection. Il faut corriger ce modèle avant
d'évaluer la localisation sur les données de la campagne.

## 2. Ce qui a été mis en place

`scripts/enterprise_campaign.py` construit la topologie intégrée et y ajoute :

- **le collecteur** `smi-coll` (10.20.60.20/27, VLAN 60 sur SW-SRV, TCP 5140). Il horodate à la réception
  chaque ligne, chaque battement et chaque sondage (`collecte/flux.jsonl`, `battements.jsonl`, `sondages.jsonl`).
  Une règle `SUP-01-permit-collecteur` en tête de ACL_GUEST_IN et ACL_STAFF_IN laisse passer les relais des
  terminaux Wi-Fi ;
- **un relais par nœud** (classes B et C) : il lit les journaux du nœud et les envoie par le réseau de données,
  avec un battement par seconde. Les lignes qui ne passent pas attendent dans une file bornée ; les battements ne
  sont jamais mis en file ;
- **le réseau de gestion séparé** (H-OOB, pont `smi-mgmt`, 10.99.0.0/24). Un agent par équipement réseau
  (10 équipements) répond aux sondages du collecteur, une fois par seconde : compteurs d'interfaces, compteurs NAT
  (R-EDGE), compteurs des règles d'accès et fin du journal du relais DHCP (DSW-1). Ces mesures ne traversent
  jamais le réseau de données ;
- **un injecteur générique** : chacun des 77 scénarios du plan a ses étapes d'injection et de rétablissement
  (`enterprise_campaign.py plan <scénario>`) ;
- **deux niveaux d'activité** (`--profil bas|haut`, §4) et, dans chaque fenêtre, les mêmes sondes : un nouveau
  visiteur (adresse MAC neuve) qui demande un bail, et le membre du personnel qui renouvelle le sien.

Les entrées du modèle sont construites à partir de `collecte/` seulement
(`enterprise_diagnostic_inputs.py collecte <lot>`). Une ligne reçue après la fin de la fenêtre plus 1 s
de grâce n'est pas disponible pour cette fenêtre.

## 3. Audit de `plan.json`

| Contrôle | Résultat |
|---|---|
| Essais | 522, tous distincts (462 en panne, 60 sains) |
| Essai partagé entre partitions | aucun (chaque essai et ses fenêtres dans une seule partie) |
| Partitions | entraînement 319, test A 155, test B 48 |
| Cibles réservées au test B | 5, chacune avec ses scénarios dans le plan |
| Essai en panne d'une cible réservée dans l'entraînement | aucun |

| Cible réservée | Scénarios | Essais (tous en test B) |
|---|---|---:|
| ACC-AP-GUEST-A | F-CUT-ACC-AP-GUEST-A | 6 |
| AP-GUEST-A | F-OFF-AP-GUEST-A | 6 |
| SRV-APP | F-OFF-SRV-APP, F-SVC-SRV-APP-Web | 12 |
| SW-SRV | F-BH-SW-SRV, F-OFF-SW-SRV | 12 |
| UP1-SW-ADM | F-CUT-UP1-SW-ADM, F-VLAN-UP1-SW-ADM-VLAN_55 | 12 |

Avant 5.1, le plan n'avait qu'un profil (T1). Les six répétitions sont maintenant réparties à moitié entre les deux
niveaux, dans chaque partie (§4) :

| Profil | Entraînement, pannes | Entraînement, sains | Test A, pannes | Test A, sains | Test B, pannes | Total |
|---|---:|---:|---:|---:|---:|---:|
| T1 (bas) | 138 | 22 | 69 | 9 | 24 | 262 |
| T2 (haut) | 138 | 21 | 69 | 8 | 24 | 260 |
| Total | 276 | 43 | 138 | 17 | 48 | 522 |

Les scénarios des cibles réservées (ici F-OFF-AP-GUEST-A) ont été joués dans le petit lot pour vérifier leur
mécanisme. Ces essais de préproduction n'entrent dans aucune partition de la campagne.

## 4. Le petit lot et les deux niveaux d'activité

Composition du lot final (`data/validation/enterprise_preproduction/20261206T143645Z/`), 37 essais :

- 4 essais sains (2 par niveau) ;
- les références, aux deux niveaux : P2 (F-CUT-ACC-POS-A, F-OFF-POS-A, l'ambiguïté), P3 (F-OFF-SW-SEC,
  F-BH-SW-SEC, les compteurs), P7 (F-LOSS-UP1-SW-SRV à 5 %, la perte vidéo) ;
- 23 mécanismes jamais pilotés, un essai chacun, à niveaux alternés : SVI 81, les deux routes, trois règles
  d'accès (81 vers 80, personnel vers intranet, visiteurs DHCP), six services (DNS, Web, NVR, application du
  contrôleur IOT-GW, relais DHCP, flux vidéo), cinq extinctions (R-EDGE, DSW-1, SRV-INFRA, AP-GUEST-A, IOT-GW),
  trou noir de DSW-1, coupures EDGE-1 et WAN, perte sur ACC-CAM-ENTREE, VLAN 70 sur UP1-SW-IOT, NAT du VLAN 50.

| Niveau | Activité par fenêtre | Essais | Détection | Fausses alertes | Temps moyen par essai |
|---|---|---:|---|---:|---:|
| bas (T1) | 1 paiement, 1 consultation, 1 répétition DNS/HTTP du personnel | 19 | 17 / 17 | 0 / 40 | 72,6 s |
| haut (T2) | 4 paiements, 3 consultations, 3 répétitions DNS/HTTP | 18 | 16 / 16 | 0 / 38 | 70,6 s |

Les sondes sont les mêmes dans toutes les fenêtres saines, en panne et rétablies : le nouveau visiteur et le
renouvellement de bail ont été tentés dans 111 fenêtres sur 111. Au niveau haut, les répétitions d'une fenêtre sont
bornées par sa durée. Une panne qui fait attendre chaque tentative en laisse donc passer moins : 2 consultations
au lieu de 3 dans 3 fenêtres en panne, 1 paiement au lieu de 4 dans 2 autres. C'est l'effet de la panne sur
l'usager, pas un choix du lanceur. Il est dans les entrées comme une observation.

Décision : les deux niveaux détectent autant, ne produisent aucune fausse alerte et coûtent le même temps. Le niveau
haut donne des signaux plus riches (plus de tentatives, de délais et de compteurs). Les six répétitions de chaque
scénario sont donc réparties trois et trois, à moitié dans chaque partie (2 + 2 en entraînement, 1 + 1 en test A,
3 + 3 en test B). Les essais sains sont alternés de la même façon (`scripts/plan_phase5.py`, `LEVELS`).

## 5. Écarts observés et corrections

Quatre passages dans la VM ont conduit au lot final. Chaque écart ci-dessous a été vu dans les données, corrigé,
puis vérifié dans le lot suivant.

| # | Écart observé | Conséquence | Correction |
|---|---|---|---|
| E1 | Le programme du relais contenait un saut de ligne littéral à la place de `\n` | aucun battement ni aucune ligne reçus | chaînes corrigées ; un test compile les trois programmes |
| E2 | udev remplaçait l'adresse MAC aléatoire des liens de gestion quelques secondes après leur création | sondages de gestion en échec de délai | adresses MAC fixes (`02:5c:…`, `02:5d:…`) ; 588 sondages réussis sur 590 au premier essai suivant |
| E3 | Le relais jetait les lignes lues pendant son délai de reprise, juste après le changement d'adresse du visiteur | fiche du visiteur perdue dans 9 fenêtres sur 15 ; P2 rejeté pour « disponibilité » | file bornée (5 000 lignes) ; les battements ne sont jamais mis en file |
| E4 | Les sondages retenus pour une fenêtre pouvaient dater d'avant l'injection ou d'après le rétablissement | le lien POS-A coupé montrait 8 paquets | un sondage compte s'il a été demandé après l'ouverture de la fenêtre et reçu avant sa fermeture |
| E5 | Les journaux syslog sont horodatés à la seconde ; la règle de 4.4 acceptait 1 s avant la fenêtre | 48 lignes sur 1 596 classées dans la mauvaise fenêtre | une ligne compte si sa seconde entière est dans la fenêtre ; aucune activité dans la première et la dernière seconde (`QUIET_S`) ; la règle de 4.4 reste utilisée pour les pilotes 4.3, dont l'évaluation ne change pas |
| E6 | Les durées étaient calculées avec l'horloge murale, et chrony est actif dans la VM | durée faussée en cas de saut d'horloge | durées (fenêtres, chronomètre, DHCP, DNS, sondages) sur `time.monotonic` ; horodatages communs aux processus sur l'horloge murale ; dérive contrôlée dans chaque fenêtre |
| E7 | La durée d'une fenêtre dépendait de la panne : 12 fenêtres en panne sur 33 dépassaient 16,5 s (jusqu'à 134 s), aucune fenêtre saine | la durée seule révélait l'étiquette | chaque usage a un budget qui s'arrête avant la dernière seconde de la fenêtre ; une étape sans budget est notée « non tentée » (échec) ; une commande qui dépasse est arrêtée (rc 124) |
| E8 | L'écriture du badge ouvrait de façon bloquante le tube nommé lu par l'application du contrôleur | avec l'application arrêtée, essai 22 en échec (rc 1, 190 s) | ouverture non bloquante, réessayée dans le budget ; essai rejoué (rc 0, 71 s) |
| E9 | La fin de fenêtre de `verite_terrain.json` était notée après l'attente des usages | fin de fenêtre fausse pour le contrôle d'ordre | fin notée au moment où la fenêtre se ferme ; les usages sont attendus ensuite, hors fenêtre |
| E10 | Les interfaces d'un équipement éteint disparaissaient des compteurs au lieu de valoir `None` | équipement éteint jamais vu muet (P3 F-OFF-SW-SEC, exact en 4.3, rejeté) | toutes les interfaces mesurées sont dans chaque fenêtre ; `None` si l'équipement n'a répondu à aucun sondage ; P3 de nouveau exact |
| E11 | La règle d'accès « visiteurs, DHCP » ne s'appliquait qu'au trafic routé (FORWARD) | le visiteur obtenait quand même son bail ; panne non détectée | une ACL entrante sur une SVI filtre aussi ce qui est adressé au routeur : le DHCPDISCOVER diffusé, pris par le relais de DSW-1, est filtré en INPUT |
| E12 | Le modèle de disponibilité faisait passer NVR (VLAN 80 sur SW-SRV) sans DSW-1, et ignorait le visiteur sans bail quand SRV-INFRA est éteint | 4 écarts réel / modèle | une source d'un autre VLAN que le 60 passe par DSW-1 ; visiteur indisponible quand SRV-INFRA est éteint ; 0 écart |
| E13 | Les lignes de démarrage et d'arrêt de dnsmasq (`started`, `exiting on receipt of SIGTERM`) arrivaient au collecteur pendant les fenêtres | marqueur d'injection dans le flux brut de 4 essais (les entrées étaient propres) | règle de relais : seules les transactions DHCP et les requêtes et réponses DNS quittent l'équipement ; 0 marqueur |
| E14 | Le NVR servait comme « dernière image » le plus grand numéro de séquence, et la caméra redémarrée recommence à 1 | après rétablissement du flux vidéo, image d'avant l'arrêt ; fausse alerte dans la fenêtre rétablie | le NVR de la campagne sert l'image produite le plus récemment |

## 6. Localisation par le modèle a priori de 4.4

| Verdict | Fenêtres en panne |
|---|---:|
| Exacte | 10 |
| Groupe accepté (P2, segment de POS-A) | 4 |
| Plusieurs causes, dont la vraie | 6 |
| Vraie cause écartée | 13 |

Les références se comportent comme en 4.3 et 4.4 : P2 donne le groupe accepté aux deux niveaux, P3 est exact
(extinction et trou noir), P7 garde la vraie cause parmi les cinq causes de perte. Les 13 rejets touchent des
mécanismes jamais pilotés, et le modèle ne décrit pas leurs effets :

- **silences en aval** : la route par défaut de DSW-1 retirée rend muets EDGE-1 et WAN. DSW-1 éteint laisse les
  commutateurs d'accès recevoir sans émettre. IOT-GW éteint fait de même sur SW-IOT. R-EDGE éteint rend muet le lien
  en amont ;
- **Wi-Fi du personnel** : le DNS externe passe par SRV-INFRA puis par le WAN. Les pannes côté WAN (routes, EDGE-1,
  WAN, R-EDGE) le font donc échouer. Sans DHCP ni relais, les noms de l'intranet et du Web ne se résolvent plus ;
- **refus immédiat** : un service arrêté (NVR, application du contrôleur) ou une route absente renvoie un refus
  immédiat (RST ou ICMP), non prévu ;
- **coupure EDGE-1 ou WAN** : le trafic arrive à la SVI 31 sans être traduit, signature que le modèle réserve à
  la NAT ;
- **flux vidéo arrêté** : la consultation échoue (image trop ancienne), non prévu ;
- **règle « visiteurs, DHCP »** : le relais ne voit plus les demandes, le modèle le croit actif.

Ces règles relèvent de `predict()` dans `scripts/enterprise_diagnostic_inputs.py`. Elles ne changent rien à la
collecte, mais les comptes `localisation_attendue` de `plan.json` (exacte / groupes) restent optimistes tant
qu'elles ne sont pas corrigées.

Détail par essai :

| Essai | Détectée | Localisation | Causes retenues | Raison du rejet de la vraie cause |
|---|---|---|---|---|
| 03-F-CUT-ACC-POS-A-bas | oui | groupe accepté | F-CUT-ACC-POS-A, F-OFF-POS-A | — |
| 04-F-CUT-ACC-POS-A-haut | oui | groupe accepté | F-CUT-ACC-POS-A, F-OFF-POS-A | — |
| 05-F-OFF-POS-A-bas | oui | groupe accepté | F-CUT-ACC-POS-A, F-OFF-POS-A | — |
| 06-F-OFF-POS-A-haut | oui | groupe accepté | F-CUT-ACC-POS-A, F-OFF-POS-A | — |
| 07-F-OFF-SW-SEC-bas | oui | exacte | F-OFF-SW-SEC | — |
| 08-F-OFF-SW-SEC-haut | oui | exacte | F-OFF-SW-SEC | — |
| 09-F-BH-SW-SEC-bas | oui | exacte | F-BH-SW-SEC | — |
| 10-F-BH-SW-SEC-haut | oui | exacte | F-BH-SW-SEC | — |
| 11-F-LOSS-UP1-SW-SRV-bas | oui | 5 causes, dont la vraie | F-LOSS-ACC-CAM-ENTREE, F-LOSS-ACC-NVR, F-LOSS-UP1-SW-SEC, F-LOSS-UP1-SW-SRV, F-RATE-ACC-CAM-ENTREE | — |
| 12-F-LOSS-UP1-SW-SRV-haut | oui | 5 causes, dont la vraie | (mêmes cinq) | — |
| 13-F-SVI-DSW-1-SVI_81-bas | oui | 2 causes, dont la vraie | F-SVI-DSW-1-SVI_81, F-VLAN-UP1-SW-SEC-VLAN_81 | — |
| 14-F-RTE-DSW-1-route_par_defaut-haut | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:dhcp-dns ; refus immédiat inexpliqué |
| 15-F-RTE-R-EDGE-route_de_retour-bas | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:dhcp-dns ; flux WIFI_PERSONNEL:intranet |
| 16-F-ACL-DSW-1-ACL_81_vers_80-haut | oui | exacte | F-ACL-DSW-1-ACL_81_vers_80 | — |
| 17-F-ACL-DSW-1-ACL_personnel_intranet-bas | oui | 2 causes, dont la vraie | F-ACL-DSW-1-ACL_personnel_intranet, F-SVC-SRV-APP-Web | — |
| 18-F-ACL-DSW-1-ACL_visiteurs_DHCP-haut | oui | vraie cause écartée | F-VLAN-UP1-SW-WIFI-VLAN_50 | relais |
| 19-F-SVC-SRV-INFRA-DNS-bas | oui | exacte | F-SVC-SRV-INFRA-DNS | — |
| 20-F-SVC-SRV-APP-Web-haut | oui | 2 causes, dont la vraie | F-ACL-DSW-1-ACL_personnel_intranet, F-SVC-SRV-APP-Web | — |
| 21-F-SVC-NVR-service_denregistrement-bas | oui | vraie cause écartée | — | refus immédiat inexpliqué |
| 22-F-SVC-IOT-GW-application_du_controleur-haut | oui | vraie cause écartée | — | refus immédiat inexpliqué |
| 23-F-SVC-DSW-1-relais_DHCP-bas | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:intranet ; flux WIFI_PERSONNEL:web |
| 24-F-SVC-CAM-ENTREE-flux_video-haut | oui | vraie cause écartée | — | flux VIDEO:CAM-ENTREE ; flux CONSULTATION:PC-SEC |
| 25-F-OFF-R-EDGE-bas | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:dhcp-dns ; lien muet en amont de la panne |
| 26-F-OFF-DSW-1-haut | oui | vraie cause écartée | — | entrées sans sortie |
| 27-F-OFF-SRV-INFRA-bas | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:intranet ; flux WIFI_PERSONNEL:web |
| 28-F-OFF-AP-GUEST-A-haut | oui | exacte | F-OFF-AP-GUEST-A | — |
| 29-F-OFF-IOT-GW-bas | oui | vraie cause écartée | — | entrées sans sortie |
| 30-F-BH-DSW-1-haut | oui | exacte | F-BH-DSW-1 | — |
| 31-F-CUT-EDGE-1-bas | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:dhcp-dns ; trafic reçu à la SVI 31 et non traduit ; refus immédiat inexpliqué |
| 32-F-CUT-WAN-haut | oui | vraie cause écartée | — | flux WIFI_PERSONNEL:dhcp-dns ; trafic reçu à la SVI 31 et non traduit ; refus immédiat inexpliqué |
| 33-F-LOSS-ACC-CAM-ENTREE-bas | oui | 5 causes, dont la vraie | (les cinq causes de perte) | — |
| 34-F-VLAN-UP1-SW-IOT-VLAN_70-haut | oui | exacte | F-VLAN-UP1-SW-IOT-VLAN_70 | — |
| 35-F-NAT-R-EDGE-NAT_VLAN_50-bas | oui | exacte | F-NAT-R-EDGE-NAT_VLAN_50 | — |

## 7. Temps réel

Toutes les durées sont mesurées avec l'horloge monotone. « Essai » va de la mise en place au démontage.
« Avec contrôle » ajoute le `down` et le contrôle de propreté du lanceur de lot.

| Mesure (37 essais du lot final) | Moyenne | Min | Max |
|---|---:|---:|---:|
| Essai avec contrôle | 71,6 s | 62,0 s | 93,8 s |
| Mise en place | 16,4 s | 10,9 s | 35,5 s |
| Démontage | 1,5 s | 0,8 s | 6,9 s |
| Trois fenêtres et leurs transitions | environ 53 s | | |

Les essais les plus longs (07, 06, 10) le sont à cause de la mise en place, qui précède toute injection. Leur
durée ne dépend donc pas de la panne.

| Famille | Essais | Moyenne | Min | Max |
|---|---:|---:|---:|---:|
| ACL | 3 | 66,9 s | 66,4 s | 67,3 s |
| COUPURE | 4 | 70,9 s | 66,9 s | 73,5 s |
| EXTINCTION | 9 | 76,0 s | 67,3 s | 93,8 s |
| NAT | 1 | 66,1 s | | |
| PERTE | 3 | 73,6 s | 72,1 s | 75,8 s |
| ROUTE | 2 | 74,1 s | 68,5 s | 79,7 s |
| SAIN | 4 | 65,3 s | 62,0 s | 70,3 s |
| SERVICE | 6 | 69,8 s | 66,9 s | 73,4 s |
| SVI | 1 | 67,3 s | | |
| TROU_NOIR | 3 | 77,5 s | 68,2 s | 84,7 s |
| VLAN_TRUNK | 1 | 65,5 s | | |

Temps de VM consacré à chaque passage de la phase 5.1 (temps d'essai, sans le contrôle de propreté) :

| Passage | Essais | Temps | Issue |
|---|---:|---:|---|
| 1 | 6 | 426 s | arrêté : fiches du visiteur perdues (E3), compteurs hors fenêtre (E4) |
| 2 | 15 | 1 011 s | arrêté pour passer les durées sur l'horloge monotone et contrôler l'attribution (E5, E6) |
| 3 | 37 | 2 983 s | complet ; a révélé E7, E10 à E14 |
| 4 (final) | 37 | 2 740 s | complet ; essai 22 en échec (E8) |
| Essai 22 rejoué | 1 | 71 s | rc 0 |
| **Total** | **96** | **7 231 s (2 h 01 min)** | |

Projection pour la collecte complète : 522 essais × 72 s ≈ **10,4 h** (`plan.json`, `duree_essai_s` = 72). Avec la
mise en place la plus lente observée (35,5 s au lieu de 16,4 s), on compte environ 13 h au plus.

Temps de chaque essai du lot final :

| Essai | Niveau | Famille | Mise en place (s) | Démontage (s) | Essai (s) | Avec contrôle (s) | rc |
|---|---|---|---:|---:|---:|---:|---:|
| 01-SAIN-bas | bas | SAIN | 18.2 | 1.5 | 69.4 | 70.3 | 0 |
| 02-SAIN-haut | haut | SAIN | 14.6 | 1.2 | 65.4 | 66.1 | 0 |
| 03-F-CUT-ACC-POS-A-bas | bas | COUPURE | 18.6 | 1.3 | 72.8 | 73.5 | 0 |
| 04-F-CUT-ACC-POS-A-haut | haut | COUPURE | 13.9 | 3.5 | 70.8 | 72.2 | 0 |
| 05-F-OFF-POS-A-bas | bas | EXTINCTION | 18.8 | 3.5 | 75.8 | 79.1 | 0 |
| 06-F-OFF-POS-A-haut | haut | EXTINCTION | 28.0 | 6.9 | 89.0 | 91.4 | 0 |
| 07-F-OFF-SW-SEC-bas | bas | EXTINCTION | 35.5 | 2.5 | 91.4 | 93.8 | 0 |
| 08-F-OFF-SW-SEC-haut | haut | EXTINCTION | 16.5 | 1.6 | 71.7 | 73.0 | 0 |
| 09-F-BH-SW-SEC-bas | bas | TROU_NOIR | 23.0 | 2.0 | 78.0 | 79.6 | 0 |
| 10-F-BH-SW-SEC-haut | haut | TROU_NOIR | 29.7 | 1.2 | 83.8 | 84.7 | 0 |
| 11-F-LOSS-UP1-SW-SRV-bas | bas | PERTE | 19.7 | 1.6 | 74.2 | 75.8 | 0 |
| 12-F-LOSS-UP1-SW-SRV-haut | haut | PERTE | 17.1 | 2.0 | 72.0 | 73.0 | 0 |
| 13-F-SVI-DSW-1-SVI_81-bas | bas | SVI | 12.4 | 1.2 | 66.5 | 67.3 | 0 |
| 14-F-RTE-DSW-1-route_par_defaut-haut | haut | ROUTE | 13.7 | 1.1 | 67.7 | 68.5 | 0 |
| 15-F-RTE-R-EDGE-route_de_retour-bas | bas | ROUTE | 25.1 | 0.9 | 79.0 | 79.7 | 0 |
| 16-F-ACL-DSW-1-ACL_81_vers_80-haut | haut | ACL | 12.8 | 0.9 | 66.6 | 67.3 | 0 |
| 17-F-ACL-DSW-1-ACL_personnel_intranet-bas | bas | ACL | 12.4 | 1.1 | 66.4 | 67.1 | 0 |
| 18-F-ACL-DSW-1-ACL_visiteurs_DHCP-haut | haut | ACL | 12.0 | 0.9 | 65.7 | 66.4 | 0 |
| 19-F-SVC-SRV-INFRA-DNS-bas | bas | SERVICE | 14.0 | 1.1 | 68.6 | 69.5 | 0 |
| 20-F-SVC-SRV-APP-Web-haut | haut | SERVICE | 14.6 | 1.4 | 68.9 | 69.7 | 0 |
| 21-F-SVC-NVR-service_denregistrement-bas | bas | SERVICE | 13.4 | 1.0 | 67.3 | 68.1 | 0 |
| 22-F-SVC-IOT-GW-application_du_controleur-haut | haut | SERVICE | 16.0 | 1.5 | 70.3 | 71.3 | 0 |
| 23-F-SVC-DSW-1-relais_DHCP-bas | bas | SERVICE | 18.2 | 0.9 | 72.5 | 73.4 | 0 |
| 24-F-SVC-CAM-ENTREE-flux_video-haut | haut | SERVICE | 12.6 | 1.0 | 66.3 | 66.9 | 0 |
| 25-F-OFF-R-EDGE-bas | bas | EXTINCTION | 19.5 | 1.2 | 73.7 | 74.5 | 0 |
| 26-F-OFF-DSW-1-haut | haut | EXTINCTION | 14.4 | 1.3 | 69.0 | 69.7 | 0 |
| 27-F-OFF-SRV-INFRA-bas | bas | EXTINCTION | 12.5 | 1.0 | 66.5 | 67.3 | 0 |
| 28-F-OFF-AP-GUEST-A-haut | haut | EXTINCTION | 13.1 | 1.0 | 67.0 | 67.8 | 0 |
| 29-F-OFF-IOT-GW-bas | bas | EXTINCTION | 12.6 | 1.3 | 66.7 | 67.5 | 0 |
| 30-F-BH-DSW-1-haut | haut | TROU_NOIR | 13.2 | 1.3 | 67.4 | 68.2 | 0 |
| 31-F-CUT-EDGE-1-bas | bas | COUPURE | 16.3 | 1.1 | 70.3 | 71.0 | 0 |
| 32-F-CUT-WAN-haut | haut | COUPURE | 12.3 | 1.0 | 66.1 | 66.9 | 0 |
| 33-F-LOSS-ACC-CAM-ENTREE-bas | bas | PERTE | 17.4 | 1.1 | 71.3 | 72.1 | 0 |
| 34-F-VLAN-UP1-SW-IOT-VLAN_70-haut | haut | VLAN_TRUNK | 11.3 | 0.8 | 64.9 | 65.5 | 0 |
| 35-F-NAT-R-EDGE-NAT_VLAN_50-bas | bas | NAT | 11.7 | 0.9 | 65.5 | 66.1 | 0 |
| 36-SAIN-bas | bas | SAIN | 11.8 | 1.0 | 62.3 | 62.9 | 0 |
| 37-SAIN-haut | haut | SAIN | 10.9 | 0.9 | 61.3 | 62.0 | 0 |

## 8. Disponibilité réelle des mesures pendant les pannes

- **Réseau de gestion** : les compteurs NAT, les compteurs des règles d'accès et le journal du relais restent
  disponibles dans toutes les fenêtres en panne du plan de données (trou noir de DSW-1, coupures EDGE-1 et WAN,
  routes, VLAN, perte). Chacun ne disparaît que si son propre équipement est éteint : NAT avec R-EDGE éteint, règles
  et relais avec DSW-1 éteint. Un équipement éteint est vu muet : SW-SEC (3 interfaces), R-EDGE (2), AP-GUEST-A (2),
  DSW-1 (21).
- **Sources des classes B et C** : ce sont les battements reçus pendant la fenêtre qui décident de leur
  disponibilité, pas le modèle. Après les corrections E3 et E12, le modèle et la mesure concordent dans les
  111 fenêtres.

## 9. Attribution des événements, ordre et horloge

Pour chaque événement reçu, `attribution()` compare la fenêtre d'origine (son horodatage, ou la seconde entière
d'une ligne syslog) à la fenêtre où le constructeur d'entrées le compte. Un événement est mal classé s'il est
compté ailleurs que dans sa fenêtre d'origine.

| Lot final | Nombre |
|---|---:|
| Événements reçus avec horodatage | 32 493 |
| dans une fenêtre | 27 288 |
| hors fenêtre (mise en place, transitions, démontage) | 5 201 |
| à cheval sur un bord (seconde coupée par le bord, jamais comptés) | 4 |
| livrés en retard (après la fin de leur fenêtre plus 1 s) | 150 |
| livrés en retard et reclassés ailleurs | **0** |
| **mal classés** | **0** |
| Sondages de gestion reçus | 22 942 |
| utilisés (demandés après l'ouverture, reçus avant la fermeture) | 17 640 |
| à cheval sur un bord (écartés) | 27 |

`ordre()` contrôle sur l'horloge monotone du lanceur que :

- toute injection a lieu entre la fin de la fenêtre saine et le début de la fenêtre en panne ;
- tout rétablissement a lieu entre la fin de la fenêtre en panne et le début de la fenêtre rétablie ;
- aucun sondage de la fenêtre en panne n'a été demandé avant l'injection ni reçu après le rétablissement ;
- les fenêtres se suivent sans se chevaucher.

Il n'y a aucun écart dans les 37 essais. La dérive de l'horloge murale, mesurée dans chaque fenêtre, est nulle
au millième de seconde.

## 10. Reproduire

Dans la VM, depuis la copie des scripts :

```
sudo python3 scripts/enterprise_campaign.py essai <scénario|SAIN> --profil bas|haut --out <dossier>
sudo python3 scripts/enterprise_campaign.py down
```

Hors de la VM, sur les preuves du dépôt :

```
python scripts/enterprise_diagnostic_inputs.py collecte data/validation/enterprise_preproduction/20261206T143645Z
python scripts/plan_phase5.py --check
python -m unittest tests.test_enterprise_campaign tests.test_enterprise_diagnostic_inputs
```

Les fichiers volumineux des preuves sont compressés (`.gz`) ; `_jsonl()` les lit tels quels. Les bornes des
fenêtres (`fenetres.jsonl`), la vérité terrain (`verite_terrain.json`) et le journal du lot (`lot.jsonl`) restent en
clair. Les entrées exportées et l'évaluation sont dans `derive/`.

## 11. Pour la collecte complète

- Lancer la campagne par lots, dans l'ordre de `plan.json`, et passer `collecte` après chaque lot. On s'arrête dès
  qu'un indicateur du §1 n'est plus à zéro : essai non propre, écart de disponibilité, marqueur, événement mal
  classé, écart d'ordre, fenêtre de durée anormale.
- Ne pas modifier le lanceur pendant la campagne. Une correction impose de rejouer les essais déjà faits.
- Corriger les règles de `predict()` listées au §6 avant d'évaluer la localisation sur les données de la campagne.
