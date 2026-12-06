# Catalogue des pannes Enterprise : scénarios et matrice de couverture (généré)

**Fichier généré** par `python scripts/build_fault_catalog.py` à partir de l'inventaire v1 et des règles du script. Ne pas éditer à la main : la méthode, les exclusions, les extensions et les pilotes sont expliqués dans [`FAULT_CATALOG.md`](FAULT_CATALOG.md). Données complètes, un scénario par entrée : [`fault_catalog/catalog.json`](fault_catalog/catalog.json).

## Comptes

| | Nombre |
|---|---:|
| Éléments filaires de la topologie v1 | 80 |
| **Cibles inventoriées** (candidats, hors EXT, R-ISP, SRV-EXTERNAL) | **77** |
| **Cibles avec au moins un scénario retenu** | **77** |
| **Cibles testables dans la VM actuelle** | **34** |
| Scénarios produits par les règles | 272 |
| Scénarios retenus | 213 |
| Scénarios exclus (raison dans la colonne « Exclusion ») | 59 |
| Scénarios retenus testables dans la VM actuelle | 97 |
| Scénarios retenus invisibles par conception (étiquetés) | 9 |

| Famille | Retenus | Testables VM |
|---|---:|---:|
| Coupure de lien (`COUPURE`) | 43 | 17 |
| Délai ajouté (`DELAI`) | 33 | 17 |
| Perte de paquets (`PERTE`) | 33 | 4 |
| Débit plafonné (`DEBIT`) | 5 | 3 |
| Extinction d'équipement (`EXTINCTION`) | 34 | 17 |
| Trou noir (liens actifs, données jetées) (`TROU_NOIR`) | 9 | 7 |
| VLAN retiré d'un trunk (`VLAN_TRUNK`) | 17 | 8 |
| Passerelle d'un VLAN hors service (SVI) (`SVI`) | 17 | 7 |
| Route absente (`ROUTE`) | 2 | 2 |
| Règle de traduction absente (`NAT`) | 7 | 4 |
| Règle d'accès erronée (refus) (`ACL`) | 4 | 4 |
| Service arrêté, équipement allumé (`SERVICE`) | 9 | 7 |

| Extension | Ce qu'elle ajoute | Scénarios à émuler qu'elle débloque | Scénarios qu'elle observe | dont sans usage touché |
|---|---|---:|---:|---:|
| `X-REDOND` | DSW-2, trunk, 8 uplinks de secours, EDGE-2 et la bascule (arbre couvrant, passerelle HSRP ou VRRP) dans la VM (T-01b) | 11 | 0 | 0 |
| `X-HOTES` | les hôtes et switches non construits : SW-COM-S, SW-OPS, caisses B à D, PC, PC-IT, PRN-OPS, CAM-PARKING, CAM-GALERIE, AP-GUEST-B | 81 | 0 | 0 |
| `X-SUP` | VLAN 90 de gestion, PC-IT et ses sondes (E-05, HC-05) | 1 | 204 | 6 |
| `X-SONDE-BORD` | sondes vers les adresses de bordure (HC-10) | 0 | 17 | 1 |
| `X-SONDE-2` | seconde source de sondes hors exploitation (HC-11) | 0 | 10 | 0 |
| `X-CTRL` | collecte du trafic de contrôle par port (BPDU, passerelle) | 0 | 36 | 10 |
| `X-FLUX` | flux des postes d'administration et des boutiques, impression (T-08) | 0 | 68 | 0 |
| `X-CHARGE` | trafic soutenu sur les flux transactionnels de la VM (paiements, DNS, HTTP répétés) : une perte de 3 % n'y laisse aucun symptôme à une requête par fenêtre (pilote P7) | 13 | 0 | 0 |
| `X-SVI` | SVI des VLAN non routés dans l'essai intégré (10, 21 à 24, 32 à 34, 40, 90) | 10 | 0 | 0 |

## Matrice zone × rôle × famille de panne

Chaque case donne **retenus / testables dans la VM**. Les trois dernières colonnes comptent les **cibles** : inventoriées, avec au moins un scénario retenu, testables dans la VM.

| Zone | Rôle | `COUPURE` | `DELAI` | `PERTE` | `DEBIT` | `EXTINCTION` | `TROU_NOIR` | `VLAN_TRUNK` | `SVI` | `ROUTE` | `NAT` | `ACL` | `SERVICE` | Cibles | Avec scénario | Testables VM |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Administration | Accès autres zones |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Administration | Lien d'accès | 3 / 1 | 3 / 1 | 3 / 0 |  |  |  |  |  |  |  |  |  | 3 | 3 | 1 |
| Administration | PC |  |  |  |  | 2 / 0 |  |  |  |  |  |  |  | 2 | 2 | 0 |
| Administration | Points d'accès |  |  |  |  | 1 / 1 |  |  |  |  |  |  |  | 1 | 1 | 1 |
| Administration | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Administration | Uplink principal | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  | 2 / 1 |  |  |  |  |  | 1 | 1 | 1 |
| Galerie nord | Accès galerie |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Galerie nord | Caisses |  |  |  |  | 2 / 1 |  |  |  |  |  |  |  | 2 | 2 | 1 |
| Galerie nord | Lien d'accès | 4 / 1 | 4 / 1 | 4 / 0 |  |  |  |  |  |  |  |  |  | 4 | 4 | 1 |
| Galerie nord | PC |  |  |  |  | 2 / 0 |  |  |  |  |  |  |  | 2 | 2 | 0 |
| Galerie nord | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Galerie nord | Uplink principal | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  | 4 / 1 |  |  |  |  |  | 1 | 1 | 1 |
| Galerie sud | Accès galerie |  |  |  |  | 1 / 0 | 1 / 0 |  |  |  |  |  |  | 1 | 1 | 0 |
| Galerie sud | Caisses |  |  |  |  | 2 / 0 |  |  |  |  |  |  |  | 2 | 2 | 0 |
| Galerie sud | Lien d'accès | 4 / 0 | 4 / 0 | 4 / 0 |  |  |  |  |  |  |  |  |  | 4 | 4 | 0 |
| Galerie sud | PC |  |  |  |  | 2 / 0 |  |  |  |  |  |  |  | 2 | 2 | 0 |
| Galerie sud | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Galerie sud | Uplink principal | 1 / 0 | 1 / 0 | 1 / 0 |  |  |  | 4 / 0 |  |  |  |  |  | 1 | 1 | 0 |
| Exploitation | Accès autres zones |  |  |  |  | 1 / 0 | 1 / 0 |  |  |  |  |  |  | 1 | 1 | 0 |
| Exploitation | Imprimante |  |  |  |  | 1 / 0 |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Exploitation | Lien d'accès | 2 / 0 | 2 / 0 | 2 / 0 |  |  |  |  |  |  |  |  |  | 2 | 2 | 0 |
| Exploitation | Station de supervision |  |  |  |  | 1 / 0 |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Exploitation | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Exploitation | Uplink principal | 1 / 0 | 1 / 0 | 1 / 0 |  |  |  | 1 / 0 |  |  |  |  |  | 1 | 1 | 0 |
| Salle serveurs | Accès autres zones |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Salle serveurs | Lien d'accès | 3 / 3 | 3 / 3 | 3 / 1 | 1 / 1 |  |  |  |  |  |  |  |  | 3 | 3 | 3 |
| Salle serveurs | Serveurs |  |  |  |  | 3 / 3 |  |  |  |  |  |  | 4 / 4 | 3 | 3 | 3 |
| Salle serveurs | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Salle serveurs | Uplink principal | 1 / 1 | 1 / 1 | 1 / 1 |  |  |  | 2 / 2 |  |  |  |  |  | 1 | 1 | 1 |
| Wi-Fi visiteurs | Accès autres zones |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Wi-Fi visiteurs | Lien d'accès | 2 / 1 | 2 / 1 | 2 / 0 |  |  |  |  |  |  |  |  |  | 2 | 2 | 1 |
| Wi-Fi visiteurs | Points d'accès |  |  |  |  | 2 / 1 |  |  |  |  |  |  |  | 2 | 2 | 1 |
| Wi-Fi visiteurs | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Wi-Fi visiteurs | Uplink principal | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  | 1 / 1 |  |  |  |  |  | 1 | 1 | 1 |
| Sécurité | Accès autres zones |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Sécurité | Caméras |  |  |  |  | 3 / 1 |  |  |  |  |  |  | 3 / 1 | 3 | 3 | 1 |
| Sécurité | Lien d'accès | 4 / 2 | 4 / 2 | 4 / 1 | 3 / 1 |  |  |  |  |  |  |  |  | 4 | 4 | 2 |
| Sécurité | PC |  |  |  |  | 1 / 1 |  |  |  |  |  |  |  | 1 | 1 | 1 |
| Sécurité | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Sécurité | Uplink principal | 1 / 1 | 1 / 1 | 1 / 1 |  |  |  | 2 / 2 |  |  |  |  |  | 1 | 1 | 1 |
| Bâtiment / IoT | Accès autres zones |  |  |  |  | 1 / 1 | 1 / 1 |  |  |  |  |  |  | 1 | 1 | 1 |
| Bâtiment / IoT | Lien d'accès | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  |  |  |  |  |  |  | 1 | 1 | 1 |
| Bâtiment / IoT | Passerelle IoT |  |  |  |  | 1 / 1 |  |  |  |  |  |  | 1 / 1 | 1 | 1 | 1 |
| Bâtiment / IoT | Uplink de secours (bloqué) | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Bâtiment / IoT | Uplink principal | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  | 1 / 1 |  |  |  |  |  | 1 | 1 | 1 |
| Cœur | Distribution active |  |  |  |  | 1 / 1 | 1 / 1 |  | 17 / 7 | 1 / 1 |  | 4 / 4 | 1 / 1 | 1 | 1 | 1 |
| Cœur | Distribution de secours |  |  |  |  | 1 / 0 |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Cœur | Trunk entre distributions | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Bordure | Bordure active | 1 / 1 | 1 / 1 | 1 / 0 |  |  |  |  |  |  |  |  |  | 1 | 1 | 1 |
| Bordure | Bordure de secours | 1 / 0 |  |  |  |  |  |  |  |  |  |  |  | 1 | 1 | 0 |
| Bordure | Routeur de bordure |  |  |  |  | 1 / 1 |  |  |  | 1 / 1 | 7 / 4 |  |  | 1 | 1 | 1 |
| Bordure | WAN | 1 / 1 | 1 / 1 | 1 / 0 | 1 / 1 |  |  |  |  |  |  |  |  | 1 | 1 | 1 |
| **Total** | | **43 / 17** | **33 / 17** | **33 / 4** | **5 / 3** | **34 / 17** | **9 / 7** | **17 / 8** | **17 / 7** | **2 / 2** | **7 / 4** | **4 / 4** | **9 / 7** | **77** | **77** | **34** |

## Scénarios par zone

Colonnes :
- **Vérité terrain** : cible exacte, objet, famille et mode injectés. Elle n'est jamais une entrée du diagnostic ;
- **Usages touchés** : en conception (topologie v1 complète) ; puis dans la VM actuelle ;
- **Mesures** : celles que le diagnostic peut utiliser ; en *italique* celles qui demandent une extension. Toujours exclues : G3 : état administratif, porteuse, files tc, route absente côté émetteur. Ils révèlent l'injection : vérité terrain, jamais entrée du diagnostic.
- **Prérequis** : extensions nécessaires pour émuler le scénario (vide : faisable dans la VM actuelle).

### Administration

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-ADM` | **UP1-SW-ADM** — `COUPURE`, coupure franche | Wi-Fi personnel (dhcp-dns, intranet, web); administration (PC-ADM1, PC-ADM2) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | Wi-Fi personnel (dhcp-dns, intranet, web) | *APP-POSTES*, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-ADM (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-ADM<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-ADM` | **UP1-SW-ADM** — `DELAI`, délai ajouté, 20 ms | Wi-Fi personnel (dhcp-dns, intranet, web); administration (PC-ADM1, PC-ADM2) | Wi-Fi personnel (dhcp-dns, intranet, web) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-ADM<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-ADM` | **UP1-SW-ADM** — `PERTE`, perte aléatoire, 3 % | Wi-Fi personnel (dhcp-dns, intranet, web); administration (PC-ADM1, PC-ADM2) | — | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-ADM<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-CHARGE | non |
| `F-VLAN-UP1-SW-ADM-VLAN_10` | **UP1-SW-ADM / VLAN 10** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | administration (PC-ADM1, PC-ADM2) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-ADM-VLAN_55` | **UP1-SW-ADM / VLAN 55** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | Wi-Fi personnel (dhcp-dns, intranet, web) | Wi-Fi personnel (dhcp-dns, intranet, web) | APP-WIFI, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-CUT-UP2-SW-ADM` | **UP2-SW-ADM** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-PC-ADM1` | **ACC-PC-ADM1** — `COUPURE`, coupure franche | administration (PC-ADM1) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-ADM1 (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-ADM | X-HOTES | non |
| `F-CUT-ACC-PC-ADM2` | **ACC-PC-ADM2** — `COUPURE`, coupure franche | administration (PC-ADM2) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-ADM2 (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-ADM | X-HOTES | non |
| `F-CUT-ACC-AP-STAFF` | **ACC-AP-STAFF** — `COUPURE`, coupure franche | Wi-Fi personnel (dhcp-dns, intranet, web) | Wi-Fi personnel (dhcp-dns, intranet, web) | APP-WIFI, CNT-IF, *SONDE-IT* | extinction de AP-STAFF (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-ADM | — | oui |
| `F-DLY-ACC-PC-ADM1` | **ACC-PC-ADM1** — `DELAI`, délai ajouté, 20 ms | administration (PC-ADM1) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-ADM1 ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand PC-ADM1 est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-PC-ADM2` | **ACC-PC-ADM2** — `DELAI`, délai ajouté, 20 ms | administration (PC-ADM2) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-ADM2 ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand PC-ADM2 est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-AP-STAFF` | **ACC-AP-STAFF** — `DELAI`, délai ajouté, 20 ms | Wi-Fi personnel (dhcp-dns, intranet, web) | Wi-Fi personnel (dhcp-dns, intranet, web) | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-STAFF ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand AP-STAFF est le seul hôte actif de la zone | — | oui |
| `F-LOSS-ACC-PC-ADM1` | **ACC-PC-ADM1** — `PERTE`, perte aléatoire, 5 % | administration (PC-ADM1) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-ADM1 ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand PC-ADM1 est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-ADM2` | **ACC-PC-ADM2** — `PERTE`, perte aléatoire, 5 % | administration (PC-ADM2) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-ADM2 ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand PC-ADM2 est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-AP-STAFF` | **ACC-AP-STAFF** — `PERTE`, perte aléatoire, 5 % | Wi-Fi personnel (dhcp-dns, intranet, web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-STAFF ou du service qu'il joint<br>même dégradation sur UP1-SW-ADM quand AP-STAFF est le seul hôte actif de la zone | X-CHARGE | non |
| `F-OFF-SW-ADM` | **SW-ADM** — `EXTINCTION`, extinction | Wi-Fi personnel (dhcp-dns, intranet, web); administration (PC-ADM1, PC-ADM2) | Wi-Fi personnel (dhcp-dns, intranet, web) | *APP-POSTES*, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-ADM (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-ADM` | **SW-ADM** — `TROU_NOIR`, données jetées, liens actifs | Wi-Fi personnel (dhcp-dns, intranet, web); administration (PC-ADM1, PC-ADM2) | Wi-Fi personnel (dhcp-dns, intranet, web) | *APP-POSTES*, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-ADM (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-PC-ADM1` | **PC-ADM1** — `EXTINCTION`, extinction | administration (PC-ADM1) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-ADM1<br>arrêt du seul service applicatif de PC-ADM1 (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-PC-ADM2` | **PC-ADM2** — `EXTINCTION`, extinction | administration (PC-ADM2) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-ADM2<br>arrêt du seul service applicatif de PC-ADM2 (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-AP-STAFF` | **AP-STAFF** — `EXTINCTION`, extinction | Wi-Fi personnel (dhcp-dns, intranet, web) | Wi-Fi personnel (dhcp-dns, intranet, web) | APP-WIFI, CNT-IF, *SONDE-IT* | coupure de ACC-AP-STAFF<br>arrêt du seul service applicatif de AP-STAFF (si l'hôte en a un) | — | oui |

Exclus :

- `DEBIT` sur UP1-SW-ADM : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-ADM : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-ADM : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-ADM : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-PC-ADM1, ACC-PC-ADM2, ACC-AP-STAFF : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Galerie nord

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-COM-N` | **UP1-SW-COM-N** — `COUPURE`, coupure franche | paiement (POS-A, POS-C); boutiques (PC-SHOP-A, PC-SHOP-C) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | paiement (POS-A) | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-COM-N (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-COM-N<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-COM-N` | **UP1-SW-COM-N** — `DELAI`, délai ajouté, 20 ms | paiement (POS-A, POS-C); boutiques (PC-SHOP-A, PC-SHOP-C) | paiement (POS-A) | APP-PAY, *APP-POSTES*, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-COM-N<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-COM-N` | **UP1-SW-COM-N** — `PERTE`, perte aléatoire, 3 % | paiement (POS-A, POS-C); boutiques (PC-SHOP-A, PC-SHOP-C) | — | APP-PAY, *APP-POSTES*, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-COM-N<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-CHARGE | non |
| `F-VLAN-UP1-SW-COM-N-VLAN_21` | **UP1-SW-COM-N / VLAN 21** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | boutiques (PC-SHOP-A) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-N-VLAN_23` | **UP1-SW-COM-N / VLAN 23** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | boutiques (PC-SHOP-C) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-N-VLAN_31` | **UP1-SW-COM-N / VLAN 31** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | paiement (POS-A) | paiement (POS-A) | APP-PAY, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-VLAN-UP1-SW-COM-N-VLAN_33` | **UP1-SW-COM-N / VLAN 33** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | paiement (POS-C) | — | APP-PAY, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-CUT-UP2-SW-COM-N` | **UP2-SW-COM-N** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-PC-SHOP-A` | **ACC-PC-SHOP-A** — `COUPURE`, coupure franche | boutiques (PC-SHOP-A) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-SHOP-A (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-N | X-HOTES | non |
| `F-CUT-ACC-POS-A` | **ACC-POS-A** — `COUPURE`, coupure franche | paiement (POS-A) | paiement (POS-A) | APP-PAY, CNT-IF, *SONDE-IT* | extinction de POS-A (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-N | — | oui |
| `F-CUT-ACC-PC-SHOP-C` | **ACC-PC-SHOP-C** — `COUPURE`, coupure franche | boutiques (PC-SHOP-C) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-SHOP-C (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-N | X-HOTES | non |
| `F-CUT-ACC-POS-C` | **ACC-POS-C** — `COUPURE`, coupure franche | paiement (POS-C) | — | APP-PAY, CNT-IF, *SONDE-IT* | extinction de POS-C (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-N | X-HOTES | non |
| `F-DLY-ACC-PC-SHOP-A` | **ACC-PC-SHOP-A** — `DELAI`, délai ajouté, 20 ms | boutiques (PC-SHOP-A) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-A ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand PC-SHOP-A est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-POS-A` | **ACC-POS-A** — `DELAI`, délai ajouté, 20 ms | paiement (POS-A) | paiement (POS-A) | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-A ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand POS-A est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-PC-SHOP-C` | **ACC-PC-SHOP-C** — `DELAI`, délai ajouté, 20 ms | boutiques (PC-SHOP-C) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-C ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand PC-SHOP-C est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-POS-C` | **ACC-POS-C** — `DELAI`, délai ajouté, 20 ms | paiement (POS-C) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-C ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand POS-C est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-SHOP-A` | **ACC-PC-SHOP-A** — `PERTE`, perte aléatoire, 5 % | boutiques (PC-SHOP-A) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-A ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand PC-SHOP-A est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-POS-A` | **ACC-POS-A** — `PERTE`, perte aléatoire, 5 % | paiement (POS-A) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-A ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand POS-A est le seul hôte actif de la zone | X-CHARGE | non |
| `F-LOSS-ACC-PC-SHOP-C` | **ACC-PC-SHOP-C** — `PERTE`, perte aléatoire, 5 % | boutiques (PC-SHOP-C) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-C ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand PC-SHOP-C est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-POS-C` | **ACC-POS-C** — `PERTE`, perte aléatoire, 5 % | paiement (POS-C) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-C ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-N quand POS-C est le seul hôte actif de la zone | X-HOTES | non |
| `F-OFF-SW-COM-N` | **SW-COM-N** — `EXTINCTION`, extinction | paiement (POS-A, POS-C); boutiques (PC-SHOP-A, PC-SHOP-C) | paiement (POS-A) | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-COM-N (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-COM-N` | **SW-COM-N** — `TROU_NOIR`, données jetées, liens actifs | paiement (POS-A, POS-C); boutiques (PC-SHOP-A, PC-SHOP-C) | paiement (POS-A) | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-COM-N (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-PC-SHOP-A` | **PC-SHOP-A** — `EXTINCTION`, extinction | boutiques (PC-SHOP-A) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-SHOP-A<br>arrêt du seul service applicatif de PC-SHOP-A (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-POS-A` | **POS-A** — `EXTINCTION`, extinction | paiement (POS-A) | paiement (POS-A) | APP-PAY, CNT-IF, *SONDE-IT* | coupure de ACC-POS-A<br>arrêt du seul service applicatif de POS-A (si l'hôte en a un) | — | oui |
| `F-OFF-PC-SHOP-C` | **PC-SHOP-C** — `EXTINCTION`, extinction | boutiques (PC-SHOP-C) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-SHOP-C<br>arrêt du seul service applicatif de PC-SHOP-C (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-POS-C` | **POS-C** — `EXTINCTION`, extinction | paiement (POS-C) | — | APP-PAY, CNT-IF, *SONDE-IT* | coupure de ACC-POS-C<br>arrêt du seul service applicatif de POS-C (si l'hôte en a un) | X-HOTES | non |

Exclus :

- `DEBIT` sur UP1-SW-COM-N : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-COM-N : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-COM-N : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-COM-N : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-PC-SHOP-A, ACC-POS-A, ACC-PC-SHOP-C, ACC-POS-C : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Galerie sud

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-COM-S` | **UP1-SW-COM-S** — `COUPURE`, coupure franche | paiement (POS-B, POS-D); boutiques (PC-SHOP-B, PC-SHOP-D) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | — | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-COM-S (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-COM-S<br>panne sur DSW-1 limitée à ce port | X-HOTES | non |
| `F-DLY-UP1-SW-COM-S` | **UP1-SW-COM-S** — `DELAI`, délai ajouté, 20 ms | paiement (POS-B, POS-D); boutiques (PC-SHOP-B, PC-SHOP-D) | — | APP-PAY, *APP-POSTES*, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-COM-S<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-HOTES | non |
| `F-LOSS-UP1-SW-COM-S` | **UP1-SW-COM-S** — `PERTE`, perte aléatoire, 3 % | paiement (POS-B, POS-D); boutiques (PC-SHOP-B, PC-SHOP-D) | — | APP-PAY, *APP-POSTES*, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-COM-S<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-S-VLAN_22` | **UP1-SW-COM-S / VLAN 22** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | boutiques (PC-SHOP-B) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-S-VLAN_24` | **UP1-SW-COM-S / VLAN 24** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | boutiques (PC-SHOP-D) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-S-VLAN_32` | **UP1-SW-COM-S / VLAN 32** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | paiement (POS-B) | — | APP-PAY, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-VLAN-UP1-SW-COM-S-VLAN_34` | **UP1-SW-COM-S / VLAN 34** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | paiement (POS-D) | — | APP-PAY, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-CUT-UP2-SW-COM-S` | **UP2-SW-COM-S** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-PC-SHOP-B` | **ACC-PC-SHOP-B** — `COUPURE`, coupure franche | boutiques (PC-SHOP-B) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-SHOP-B (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-S | X-HOTES | non |
| `F-CUT-ACC-POS-B` | **ACC-POS-B** — `COUPURE`, coupure franche | paiement (POS-B) | — | APP-PAY, CNT-IF, *SONDE-IT* | extinction de POS-B (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-S | X-HOTES | non |
| `F-CUT-ACC-PC-SHOP-D` | **ACC-PC-SHOP-D** — `COUPURE`, coupure franche | boutiques (PC-SHOP-D) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | extinction de PC-SHOP-D (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-S | X-HOTES | non |
| `F-CUT-ACC-POS-D` | **ACC-POS-D** — `COUPURE`, coupure franche | paiement (POS-D) | — | APP-PAY, CNT-IF, *SONDE-IT* | extinction de POS-D (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-COM-S | X-HOTES | non |
| `F-DLY-ACC-PC-SHOP-B` | **ACC-PC-SHOP-B** — `DELAI`, délai ajouté, 20 ms | boutiques (PC-SHOP-B) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-B ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand PC-SHOP-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-POS-B` | **ACC-POS-B** — `DELAI`, délai ajouté, 20 ms | paiement (POS-B) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-B ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand POS-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-PC-SHOP-D` | **ACC-PC-SHOP-D** — `DELAI`, délai ajouté, 20 ms | boutiques (PC-SHOP-D) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-D ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand PC-SHOP-D est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-POS-D` | **ACC-POS-D** — `DELAI`, délai ajouté, 20 ms | paiement (POS-D) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-D ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand POS-D est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-SHOP-B` | **ACC-PC-SHOP-B** — `PERTE`, perte aléatoire, 5 % | boutiques (PC-SHOP-B) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-B ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand PC-SHOP-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-POS-B` | **ACC-POS-B** — `PERTE`, perte aléatoire, 5 % | paiement (POS-B) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-B ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand POS-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-SHOP-D` | **ACC-PC-SHOP-D** — `PERTE`, perte aléatoire, 5 % | boutiques (PC-SHOP-D) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SHOP-D ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand PC-SHOP-D est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-POS-D` | **ACC-POS-D** — `PERTE`, perte aléatoire, 5 % | paiement (POS-D) | — | APP-PAY, CNT-IF, *SONDE-IT* | lenteur ou charge de POS-D ou du service qu'il joint<br>même dégradation sur UP1-SW-COM-S quand POS-D est le seul hôte actif de la zone | X-HOTES | non |
| `F-OFF-SW-COM-S` | **SW-COM-S** — `EXTINCTION`, extinction | paiement (POS-B, POS-D); boutiques (PC-SHOP-B, PC-SHOP-D) | — | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-COM-S (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | X-HOTES | non |
| `F-BH-SW-COM-S` | **SW-COM-S** — `TROU_NOIR`, données jetées, liens actifs | paiement (POS-B, POS-D); boutiques (PC-SHOP-B, PC-SHOP-D) | — | APP-PAY, *APP-POSTES*, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-COM-S (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | X-HOTES | non |
| `F-OFF-PC-SHOP-B` | **PC-SHOP-B** — `EXTINCTION`, extinction | boutiques (PC-SHOP-B) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-SHOP-B<br>arrêt du seul service applicatif de PC-SHOP-B (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-POS-B` | **POS-B** — `EXTINCTION`, extinction | paiement (POS-B) | — | APP-PAY, CNT-IF, *SONDE-IT* | coupure de ACC-POS-B<br>arrêt du seul service applicatif de POS-B (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-PC-SHOP-D` | **PC-SHOP-D** — `EXTINCTION`, extinction | boutiques (PC-SHOP-D) | — | *APP-POSTES*, CNT-IF, *SONDE-IT* | coupure de ACC-PC-SHOP-D<br>arrêt du seul service applicatif de PC-SHOP-D (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-POS-D` | **POS-D** — `EXTINCTION`, extinction | paiement (POS-D) | — | APP-PAY, CNT-IF, *SONDE-IT* | coupure de ACC-POS-D<br>arrêt du seul service applicatif de POS-D (si l'hôte en a un) | X-HOTES | non |

Exclus :

- `DEBIT` sur UP1-SW-COM-S : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-COM-S : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-COM-S : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-COM-S : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-PC-SHOP-B, ACC-POS-B, ACC-PC-SHOP-D, ACC-POS-D : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Exploitation

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-OPS` | **UP1-SW-OPS** — `COUPURE`, coupure franche | supervision (PC-IT) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | — | CNT-IF, *CTRL*, *SONDE-2*, *SONDE-IT* | extinction ou trou noir de SW-OPS (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-OPS<br>panne sur DSW-1 limitée à ce port | X-HOTES | non |
| `F-DLY-UP1-SW-OPS` | **UP1-SW-OPS** — `DELAI`, délai ajouté, 20 ms | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-OPS<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-HOTES | non |
| `F-LOSS-UP1-SW-OPS` | **UP1-SW-OPS** — `PERTE`, perte aléatoire, 3 % | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-OPS<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-HOTES | non |
| `F-VLAN-UP1-SW-OPS-VLAN_40` | **UP1-SW-OPS / VLAN 40** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | X-HOTES | non |
| `F-CUT-UP2-SW-OPS` | **UP2-SW-OPS** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-PC-IT` | **ACC-PC-IT** — `COUPURE`, coupure franche | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | extinction de PC-IT (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-OPS | X-HOTES | non |
| `F-CUT-ACC-PRN-OPS` | **ACC-PRN-OPS** — `COUPURE`, coupure franche | aucun | — | CNT-IF, *SONDE-IT* | extinction de PRN-OPS (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-OPS | X-HOTES | non |
| `F-DLY-ACC-PC-IT` | **ACC-PC-IT** — `DELAI`, délai ajouté, 20 ms | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | lenteur ou charge de PC-IT ou du service qu'il joint<br>même dégradation sur UP1-SW-OPS quand PC-IT est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-PRN-OPS` | **ACC-PRN-OPS** — `DELAI`, délai ajouté, 20 ms | aucun | — | CNT-IF, *SONDE-IT* | lenteur ou charge de PRN-OPS ou du service qu'il joint<br>même dégradation sur UP1-SW-OPS quand PRN-OPS est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-IT` | **ACC-PC-IT** — `PERTE`, perte aléatoire, 5 % | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | lenteur ou charge de PC-IT ou du service qu'il joint<br>même dégradation sur UP1-SW-OPS quand PC-IT est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PRN-OPS` | **ACC-PRN-OPS** — `PERTE`, perte aléatoire, 5 % | aucun | — | CNT-IF, *SONDE-IT* | lenteur ou charge de PRN-OPS ou du service qu'il joint<br>même dégradation sur UP1-SW-OPS quand PRN-OPS est le seul hôte actif de la zone | X-HOTES | non |
| `F-OFF-SW-OPS` | **SW-OPS** — `EXTINCTION`, extinction | supervision (PC-IT) | — | CNT-IF, *CTRL*, *SONDE-2*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-OPS (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | X-HOTES | non |
| `F-BH-SW-OPS` | **SW-OPS** — `TROU_NOIR`, données jetées, liens actifs | supervision (PC-IT) | — | CNT-IF, *CTRL*, *SONDE-2*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-OPS (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | X-HOTES | non |
| `F-OFF-PC-IT` | **PC-IT** — `EXTINCTION`, extinction | supervision (PC-IT) | — | CNT-IF, *SONDE-2*, *SONDE-IT* | coupure de ACC-PC-IT<br>arrêt du seul service applicatif de PC-IT (si l'hôte en a un) | X-SUP | non |
| `F-OFF-PRN-OPS` | **PRN-OPS** — `EXTINCTION`, extinction | aucun | — | CNT-IF, *SONDE-IT* | coupure de ACC-PRN-OPS<br>arrêt du seul service applicatif de PRN-OPS (si l'hôte en a un) | X-HOTES | non |

Exclus :

- `DEBIT` sur UP1-SW-OPS : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-OPS : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-OPS : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-OPS : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-PC-IT, ACC-PRN-OPS : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Salle serveurs

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-SRV` | **UP1-SW-SRV** — `COUPURE`, coupure franche | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | vidéo (CAM-ENTREE); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-SRV (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-SRV<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-SRV` | **UP1-SW-SRV** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-B:dhcp); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | vidéo (CAM-ENTREE); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-SRV<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-SRV` | **UP1-SW-SRV** — `PERTE`, perte aléatoire, 3 % | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-B:dhcp); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | vidéo (CAM-ENTREE) | *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-SRV<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-VLAN-UP1-SW-SRV-VLAN_60` | **UP1-SW-SRV / VLAN 60** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-VLAN-UP1-SW-SRV-VLAN_80` | **UP1-SW-SRV / VLAN 80** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-CUT-UP2-SW-SRV` | **UP2-SW-SRV** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-SRV-APP` | **ACC-SRV-APP** — `COUPURE`, coupure franche | Wi-Fi personnel (intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi personnel (intranet) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | extinction de SRV-APP (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SRV | — | oui |
| `F-CUT-ACC-SRV-INFRA` | **ACC-SRV-INFRA** — `COUPURE`, coupure franche | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns); administration (PC-ADM1, PC-ADM2) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | extinction de SRV-INFRA (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SRV | — | oui |
| `F-CUT-ACC-NVR` | **ACC-NVR** — `COUPURE`, coupure franche | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, CNT-IF, *SONDE-IT* | extinction de NVR (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SRV | — | oui |
| `F-DLY-ACC-SRV-APP` | **ACC-SRV-APP** — `DELAI`, délai ajouté, 20 ms | Wi-Fi personnel (intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi personnel (intranet) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de SRV-APP ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand SRV-APP est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-SRV-INFRA` | **ACC-SRV-INFRA** — `DELAI`, délai ajouté, 20 ms | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-B:dhcp); Wi-Fi personnel (dhcp-dns); administration (PC-ADM1, PC-ADM2) | Wi-Fi visiteurs (AP-GUEST-A:dhcp); Wi-Fi personnel (dhcp-dns) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de SRV-INFRA ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand SRV-INFRA est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-NVR` | **ACC-NVR** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de NVR ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand NVR est le seul hôte actif de la zone | — | oui |
| `F-LOSS-ACC-SRV-APP` | **ACC-SRV-APP** — `PERTE`, perte aléatoire, 5 % | Wi-Fi personnel (intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | — | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de SRV-APP ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand SRV-APP est le seul hôte actif de la zone | X-CHARGE | non |
| `F-LOSS-ACC-SRV-INFRA` | **ACC-SRV-INFRA** — `PERTE`, perte aléatoire, 5 % | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-B:dhcp); Wi-Fi personnel (dhcp-dns); administration (PC-ADM1, PC-ADM2) | — | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de SRV-INFRA ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand SRV-INFRA est le seul hôte actif de la zone | X-CHARGE | non |
| `F-LOSS-ACC-NVR` | **ACC-NVR** — `PERTE`, perte aléatoire, 5 % | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de NVR ou du service qu'il joint<br>même dégradation sur UP1-SW-SRV quand NVR est le seul hôte actif de la zone | — | oui |
| `F-RATE-ACC-NVR` | **ACC-NVR** — `DEBIT`, débit plafonné sous le débit vidéo, à fixer avec le débit caméra (T-08) | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, CNT-IF, *SONDE-IT* | débit vidéo de la caméra réduit à la source (réglage)<br>saturation du NVR | — | oui |
| `F-OFF-SW-SRV` | **SW-SRV** — `EXTINCTION`, extinction | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | vidéo (CAM-ENTREE); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-SRV (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-SRV` | **SW-SRV** — `TROU_NOIR`, données jetées, liens actifs | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | vidéo (CAM-ENTREE); consultation (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-SRV (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-SRV-APP` | **SRV-APP** — `EXTINCTION`, extinction | Wi-Fi personnel (intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi personnel (intranet) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | coupure de ACC-SRV-APP<br>arrêt du seul service applicatif de SRV-APP (si l'hôte en a un) | — | oui |
| `F-OFF-SRV-INFRA` | **SRV-INFRA** — `EXTINCTION`, extinction | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns); administration (PC-ADM1, PC-ADM2) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns) | *APP-POSTES*, APP-WIFI, CNT-IF, *SONDE-IT* | coupure de ACC-SRV-INFRA<br>arrêt du seul service applicatif de SRV-INFRA (si l'hôte en a un) | — | oui |
| `F-OFF-NVR` | **NVR** — `EXTINCTION`, extinction | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, CNT-IF, *SONDE-IT* | coupure de ACC-NVR<br>arrêt du seul service applicatif de NVR (si l'hôte en a un) | — | oui |
| `F-SVC-SRV-INFRA-DHCP` | **SRV-INFRA / DHCP** — `SERVICE`, service arrêté | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns) | APP-WIFI, LOG-SVC, *SONDE-IT* | extinction de SRV-INFRA ou coupure de ACC-SRV-INFRA (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |
| `F-SVC-SRV-INFRA-DNS` | **SRV-INFRA / DNS** — `SERVICE`, service arrêté | Wi-Fi personnel (dhcp-dns); administration (PC-ADM1, PC-ADM2) | Wi-Fi personnel (dhcp-dns) | *APP-POSTES*, APP-WIFI, LOG-SVC, *SONDE-IT* | extinction de SRV-INFRA ou coupure de ACC-SRV-INFRA (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |
| `F-SVC-SRV-APP-Web` | **SRV-APP / Web** — `SERVICE`, service arrêté | Wi-Fi personnel (intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi personnel (intranet) | *APP-POSTES*, APP-WIFI, LOG-SVC, *SONDE-IT* | extinction de SRV-APP ou coupure de ACC-SRV-APP (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |
| `F-SVC-NVR-service_d'enregistrement` | **NVR / service d'enregistrement** — `SERVICE`, service arrêté | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC) | APP-VID, LOG-SVC, *SONDE-IT* | extinction de NVR ou coupure de ACC-NVR (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |

Exclus :

- `DEBIT` sur UP1-SW-SRV : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-SRV : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-SRV : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-SRV : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-SRV-APP, ACC-SRV-INFRA : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Wi-Fi visiteurs

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-WIFI` | **UP1-SW-WIFI** — `COUPURE`, coupure franche | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-WIFI (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-WIFI<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-WIFI` | **UP1-SW-WIFI** — `DELAI`, délai ajouté, 20 ms | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-WIFI<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-WIFI` | **UP1-SW-WIFI** — `PERTE`, perte aléatoire, 3 % | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-WIFI<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-CHARGE | non |
| `F-VLAN-UP1-SW-WIFI-VLAN_50` | **UP1-SW-WIFI / VLAN 50** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-CUT-UP2-SW-WIFI` | **UP2-SW-WIFI** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-AP-GUEST-A` | **ACC-AP-GUEST-A** — `COUPURE`, coupure franche | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *SONDE-IT* | extinction de AP-GUEST-A (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-WIFI | — | oui |
| `F-CUT-ACC-AP-GUEST-B` | **ACC-AP-GUEST-B** — `COUPURE`, coupure franche | Wi-Fi visiteurs (AP-GUEST-B:dhcp, AP-GUEST-B:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | extinction de AP-GUEST-B (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-WIFI | X-HOTES | non |
| `F-DLY-ACC-AP-GUEST-A` | **ACC-AP-GUEST-A** — `DELAI`, délai ajouté, 20 ms | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-GUEST-A ou du service qu'il joint<br>même dégradation sur UP1-SW-WIFI quand AP-GUEST-A est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-AP-GUEST-B` | **ACC-AP-GUEST-B** — `DELAI`, délai ajouté, 20 ms | Wi-Fi visiteurs (AP-GUEST-B:dhcp, AP-GUEST-B:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-GUEST-B ou du service qu'il joint<br>même dégradation sur UP1-SW-WIFI quand AP-GUEST-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-AP-GUEST-A` | **ACC-AP-GUEST-A** — `PERTE`, perte aléatoire, 5 % | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-GUEST-A ou du service qu'il joint<br>même dégradation sur UP1-SW-WIFI quand AP-GUEST-A est le seul hôte actif de la zone | X-CHARGE | non |
| `F-LOSS-ACC-AP-GUEST-B` | **ACC-AP-GUEST-B** — `PERTE`, perte aléatoire, 5 % | Wi-Fi visiteurs (AP-GUEST-B:dhcp, AP-GUEST-B:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | lenteur ou charge de AP-GUEST-B ou du service qu'il joint<br>même dégradation sur UP1-SW-WIFI quand AP-GUEST-B est le seul hôte actif de la zone | X-HOTES | non |
| `F-OFF-SW-WIFI` | **SW-WIFI** — `EXTINCTION`, extinction | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-WIFI (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-WIFI` | **SW-WIFI** — `TROU_NOIR`, données jetées, liens actifs | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-WIFI (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-AP-GUEST-A` | **AP-GUEST-A** — `EXTINCTION`, extinction | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-IF, *SONDE-IT* | coupure de ACC-AP-GUEST-A<br>arrêt du seul service applicatif de AP-GUEST-A (si l'hôte en a un) | — | oui |
| `F-OFF-AP-GUEST-B` | **AP-GUEST-B** — `EXTINCTION`, extinction | Wi-Fi visiteurs (AP-GUEST-B:dhcp, AP-GUEST-B:web) | — | APP-WIFI, CNT-IF, *SONDE-IT* | coupure de ACC-AP-GUEST-B<br>arrêt du seul service applicatif de AP-GUEST-B (si l'hôte en a un) | X-HOTES | non |

Exclus :

- `DEBIT` sur UP1-SW-WIFI : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-WIFI : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-WIFI : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-WIFI : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-AP-GUEST-A, ACC-AP-GUEST-B : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Sécurité

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-SEC` | **UP1-SW-SEC** — `COUPURE`, coupure franche | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-SEC (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-SEC<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-SEC` | **UP1-SW-SEC** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-SEC<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-SEC` | **UP1-SW-SEC** — `PERTE`, perte aléatoire, 3 % | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC) | vidéo (CAM-ENTREE) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-SEC<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-VLAN-UP1-SW-SEC-VLAN_80` | **UP1-SW-SEC / VLAN 80** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-VLAN-UP1-SW-SEC-VLAN_81` | **UP1-SW-SEC / VLAN 81** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | consultation (PC-SEC); parking (PC-SEC) | consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-CUT-UP2-SW-SEC` | **UP2-SW-SEC** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-PC-SEC` | **ACC-PC-SEC** — `COUPURE`, coupure franche | consultation (PC-SEC); parking (PC-SEC) | consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | extinction de PC-SEC (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SEC | — | oui |
| `F-CUT-ACC-CAM-ENTREE` | **ACC-CAM-ENTREE** — `COUPURE`, coupure franche | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | extinction de CAM-ENTREE (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SEC | — | oui |
| `F-CUT-ACC-CAM-PARKING` | **ACC-CAM-PARKING** — `COUPURE`, coupure franche | vidéo (CAM-PARKING) | — | APP-VID, CNT-IF, *SONDE-IT* | extinction de CAM-PARKING (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SEC | X-HOTES | non |
| `F-CUT-ACC-CAM-GALERIE` | **ACC-CAM-GALERIE** — `COUPURE`, coupure franche | vidéo (CAM-GALERIE) | — | APP-VID, CNT-IF, *SONDE-IT* | extinction de CAM-GALERIE (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-SEC | X-HOTES | non |
| `F-DLY-ACC-PC-SEC` | **ACC-PC-SEC** — `DELAI`, délai ajouté, 20 ms | consultation (PC-SEC); parking (PC-SEC) | consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SEC ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand PC-SEC est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-CAM-ENTREE` | **ACC-CAM-ENTREE** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-ENTREE ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-ENTREE est le seul hôte actif de la zone | — | oui |
| `F-DLY-ACC-CAM-PARKING` | **ACC-CAM-PARKING** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-PARKING) | — | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-PARKING ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-PARKING est le seul hôte actif de la zone | X-HOTES | non |
| `F-DLY-ACC-CAM-GALERIE` | **ACC-CAM-GALERIE** — `DELAI`, délai ajouté, 20 ms | vidéo (CAM-GALERIE) | — | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-GALERIE ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-GALERIE est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-PC-SEC` | **ACC-PC-SEC** — `PERTE`, perte aléatoire, 5 % | consultation (PC-SEC); parking (PC-SEC) | — | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de PC-SEC ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand PC-SEC est le seul hôte actif de la zone | X-CHARGE | non |
| `F-LOSS-ACC-CAM-ENTREE` | **ACC-CAM-ENTREE** — `PERTE`, perte aléatoire, 5 % | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-ENTREE ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-ENTREE est le seul hôte actif de la zone | — | oui |
| `F-LOSS-ACC-CAM-PARKING` | **ACC-CAM-PARKING** — `PERTE`, perte aléatoire, 5 % | vidéo (CAM-PARKING) | — | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-PARKING ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-PARKING est le seul hôte actif de la zone | X-HOTES | non |
| `F-LOSS-ACC-CAM-GALERIE` | **ACC-CAM-GALERIE** — `PERTE`, perte aléatoire, 5 % | vidéo (CAM-GALERIE) | — | APP-VID, CNT-IF, *SONDE-IT* | lenteur ou charge de CAM-GALERIE ou du service qu'il joint<br>même dégradation sur UP1-SW-SEC quand CAM-GALERIE est le seul hôte actif de la zone | X-HOTES | non |
| `F-RATE-ACC-CAM-ENTREE` | **ACC-CAM-ENTREE** — `DEBIT`, débit plafonné sous le débit vidéo, à fixer avec le débit caméra (T-08) | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | débit vidéo de la caméra réduit à la source (réglage)<br>saturation du NVR | — | oui |
| `F-RATE-ACC-CAM-PARKING` | **ACC-CAM-PARKING** — `DEBIT`, débit plafonné sous le débit vidéo, à fixer avec le débit caméra (T-08) | vidéo (CAM-PARKING) | — | APP-VID, CNT-IF, *SONDE-IT* | débit vidéo de la caméra réduit à la source (réglage)<br>saturation du NVR | X-HOTES | non |
| `F-RATE-ACC-CAM-GALERIE` | **ACC-CAM-GALERIE** — `DEBIT`, débit plafonné sous le débit vidéo, à fixer avec le débit caméra (T-08) | vidéo (CAM-GALERIE) | — | APP-VID, CNT-IF, *SONDE-IT* | débit vidéo de la caméra réduit à la source (réglage)<br>saturation du NVR | X-HOTES | non |
| `F-OFF-SW-SEC` | **SW-SEC** — `EXTINCTION`, extinction | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-SEC (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-SEC` | **SW-SEC** — `TROU_NOIR`, données jetées, liens actifs | vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC) | vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-SEC (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-PC-SEC` | **PC-SEC** — `EXTINCTION`, extinction | consultation (PC-SEC); parking (PC-SEC) | consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, CNT-IF, *SONDE-IT* | coupure de ACC-PC-SEC<br>arrêt du seul service applicatif de PC-SEC (si l'hôte en a un) | — | oui |
| `F-OFF-CAM-ENTREE` | **CAM-ENTREE** — `EXTINCTION`, extinction | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, CNT-IF, *SONDE-IT* | coupure de ACC-CAM-ENTREE<br>arrêt du seul service applicatif de CAM-ENTREE (si l'hôte en a un) | — | oui |
| `F-OFF-CAM-PARKING` | **CAM-PARKING** — `EXTINCTION`, extinction | vidéo (CAM-PARKING) | — | APP-VID, CNT-IF, *SONDE-IT* | coupure de ACC-CAM-PARKING<br>arrêt du seul service applicatif de CAM-PARKING (si l'hôte en a un) | X-HOTES | non |
| `F-OFF-CAM-GALERIE` | **CAM-GALERIE** — `EXTINCTION`, extinction | vidéo (CAM-GALERIE) | — | APP-VID, CNT-IF, *SONDE-IT* | coupure de ACC-CAM-GALERIE<br>arrêt du seul service applicatif de CAM-GALERIE (si l'hôte en a un) | X-HOTES | non |
| `F-SVC-CAM-ENTREE-flux_vidéo` | **CAM-ENTREE / flux vidéo** — `SERVICE`, flux vidéo arrêté, caméra allumée | vidéo (CAM-ENTREE) | vidéo (CAM-ENTREE) | APP-VID, LOG-SVC, *SONDE-IT* | extinction de CAM-ENTREE ou coupure de ACC-CAM-ENTREE (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |
| `F-SVC-CAM-PARKING-flux_vidéo` | **CAM-PARKING / flux vidéo** — `SERVICE`, flux vidéo arrêté, caméra allumée | vidéo (CAM-PARKING) | — | APP-VID, LOG-SVC, *SONDE-IT* | extinction de CAM-PARKING ou coupure de ACC-CAM-PARKING (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | X-HOTES | non |
| `F-SVC-CAM-GALERIE-flux_vidéo` | **CAM-GALERIE / flux vidéo** — `SERVICE`, flux vidéo arrêté, caméra allumée | vidéo (CAM-GALERIE) | — | APP-VID, LOG-SVC, *SONDE-IT* | extinction de CAM-GALERIE ou coupure de ACC-CAM-GALERIE (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | X-HOTES | non |

Exclus :

- `DEBIT` sur UP1-SW-SEC : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-SEC : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-SEC : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-SEC : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-PC-SEC : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Bâtiment / IoT

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-UP1-SW-IOT` | **UP1-SW-IOT** — `COUPURE`, coupure franche | parking (PC-SEC) — interruption limitée à la reconvergence par l'uplink de secours, DSW-2 et le trunk [D, T-17] | parking (PC-SEC) | APP-PARK, CNT-IF, *CTRL*, *SONDE-IT* | extinction ou trou noir de SW-IOT (dans la VM, sans secours, mêmes usages coupés)<br>coupure de tous les liens d'accès de SW-IOT<br>panne sur DSW-1 limitée à ce port | — | oui |
| `F-DLY-UP1-SW-IOT` | **UP1-SW-IOT** — `DELAI`, délai ajouté, 20 ms | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-IOT<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | — | oui |
| `F-LOSS-UP1-SW-IOT` | **UP1-SW-IOT** — `PERTE`, perte aléatoire, 3 % | parking (PC-SEC) | — | APP-PARK, CNT-IF, *SONDE-IT* | même dégradation sur chacun des liens d'accès actifs de SW-IOT<br>dégradation sur un lien commun aux flux (UP1 du switch du serveur, EDGE-1)<br>lenteur des serveurs joints | X-CHARGE | non |
| `F-VLAN-UP1-SW-IOT-VLAN_70` | **UP1-SW-IOT / VLAN 70** — `VLAN_TRUNK`, VLAN métier retiré de la liste autorisée du trunk | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *SONDE-IT* | SVI du même VLAN arrêtée (pour les flux routés)<br>règle d'accès qui refuse ce VLAN<br>coupure des liens d'accès de ce VLAN | — | oui |
| `F-CUT-UP2-SW-IOT` | **UP2-SW-IOT** — `COUPURE`, coupure franche d'un lien bloqué ; invisible par conception | aucun | — | CNT-IF, *CTRL* | coupure d'un autre uplink de secours : les 8 forment un groupe ambigu<br>aucune panne (signature nulle sans X-CTRL) | X-REDOND | non |
| `F-CUT-ACC-IOT-GW` | **ACC-IOT-GW** — `COUPURE`, coupure franche | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *SONDE-IT* | extinction de IOT-GW (groupe hôte ≡ lien d'accès, distinct seulement par G3)<br>panne du port de SW-IOT | — | oui |
| `F-DLY-ACC-IOT-GW` | **ACC-IOT-GW** — `DELAI`, délai ajouté, 20 ms | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *SONDE-IT* | lenteur ou charge de IOT-GW ou du service qu'il joint<br>même dégradation sur UP1-SW-IOT quand IOT-GW est le seul hôte actif de la zone | — | oui |
| `F-LOSS-ACC-IOT-GW` | **ACC-IOT-GW** — `PERTE`, perte aléatoire, 5 % | parking (PC-SEC) | — | APP-PARK, CNT-IF, *SONDE-IT* | lenteur ou charge de IOT-GW ou du service qu'il joint<br>même dégradation sur UP1-SW-IOT quand IOT-GW est le seul hôte actif de la zone | X-CHARGE | non |
| `F-OFF-SW-IOT` | **SW-IOT** — `EXTINCTION`, extinction | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-IOT (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-BH-SW-IOT` | **SW-IOT** — `TROU_NOIR`, données jetées, liens actifs | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *CTRL*, *SONDE-IT* | trou noir ≡ extinction du même switch pour les usages ; séparés par les compteurs G2 (pilote P3 : le trou noir garde des entrées sans sortie sur ses ports, l'extinction les rend muets)<br>coupure de UP1-SW-IOT (dans la VM, sans secours)<br>coupure de tous ses liens d'accès | — | oui |
| `F-OFF-IOT-GW` | **IOT-GW** — `EXTINCTION`, extinction | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-IF, *SONDE-IT* | coupure de ACC-IOT-GW<br>arrêt du seul service applicatif de IOT-GW (si l'hôte en a un) | — | oui |
| `F-SVC-IOT-GW-application_du_contrôleur` | **IOT-GW / application du contrôleur** — `SERVICE`, application réseau du contrôleur arrêtée | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, LOG-SVC, *SONDE-IT* | extinction de IOT-GW ou coupure de ACC-IOT-GW (mais l'hôte répond encore aux sondes et ses compteurs restent actifs)<br>règle d'accès qui refuse ce service<br>erreur de configuration du service | — | oui |

Exclus :

- `DEBIT` sur UP1-SW-IOT : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `DELAI` sur UP2-SW-IOT : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `PERTE` sur UP2-SW-IOT : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur UP2-SW-IOT : lien bloqué par l'arbre couvrant : une dégradation n'a aucun effet tant qu'il ne transmet pas.
- `DEBIT` sur ACC-IOT-GW : trafic faible sur ce lien : plafond non contraignant, invisible par conception (comme L42 dans LARGE).

### Cœur

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-TRUNK` | **TRUNK** — `COUPURE`, coupure franche | aucun | — | CNT-IF, *CTRL*, *SONDE-IT* | extinction de DSW-2 : DSW-2 répond encore aux sondes si seul le trunk est coupé<br>panne de l'annonce de passerelle | X-REDOND | non |
| `F-OFF-DSW-1` | **DSW-1** — `EXTINCTION`, extinction | paiement (POS-A, POS-B, POS-C, POS-D); vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet, web); supervision (PC-IT); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) — interruption limitée à la bascule de la passerelle vers DSW-2 et la route de secours EDGE-2 [D] | paiement (POS-A); vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet, web) | APP-PARK, APP-PAY, *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | dans la VM, toute panne qui isole DSW-1<br>en conception : bascule HSRP réussie (seule la gestion .2 se tait) | — | oui |
| `F-BH-DSW-1` | **DSW-1** — `TROU_NOIR`, données jetées, liens et contrôle actifs | paiement (POS-A, POS-B, POS-C, POS-D); vidéo (CAM-ENTREE, CAM-GALERIE, CAM-PARKING); consultation (PC-SEC); parking (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet, web); supervision (PC-IT); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | paiement (POS-A); vidéo (CAM-ENTREE); consultation (PC-SEC); parking (PC-SEC); Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet, web) | APP-PARK, APP-PAY, *APP-POSTES*, APP-VID, APP-WIFI, CNT-IF, *CTRL*, *SONDE-IT* | dans la VM, toute panne qui isole DSW-1<br>en conception : bascule HSRP réussie (seule la gestion .2 se tait) | — | oui |
| `F-SVI-DSW-1-SVI_10` | **DSW-1 / SVI 10** — `SVI`, SVI arrêtée (passerelle du VLAN) | administration (PC-ADM1, PC-ADM2) | — | *APP-POSTES*, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_21` | **DSW-1 / SVI 21** — `SVI`, SVI arrêtée (passerelle du VLAN) | boutiques (PC-SHOP-A) | — | *APP-POSTES*, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_22` | **DSW-1 / SVI 22** — `SVI`, SVI arrêtée (passerelle du VLAN) | boutiques (PC-SHOP-B) | — | *APP-POSTES*, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_23` | **DSW-1 / SVI 23** — `SVI`, SVI arrêtée (passerelle du VLAN) | boutiques (PC-SHOP-C) | — | *APP-POSTES*, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_24` | **DSW-1 / SVI 24** — `SVI`, SVI arrêtée (passerelle du VLAN) | boutiques (PC-SHOP-D) | — | *APP-POSTES*, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_31` | **DSW-1 / SVI 31** — `SVI`, SVI arrêtée (passerelle du VLAN) | paiement (POS-A) | paiement (POS-A) | APP-PAY, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_32` | **DSW-1 / SVI 32** — `SVI`, SVI arrêtée (passerelle du VLAN) | paiement (POS-B) | — | APP-PAY, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_33` | **DSW-1 / SVI 33** — `SVI`, SVI arrêtée (passerelle du VLAN) | paiement (POS-C) | — | APP-PAY, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_34` | **DSW-1 / SVI 34** — `SVI`, SVI arrêtée (passerelle du VLAN) | paiement (POS-D) | — | APP-PAY, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_40` | **DSW-1 / SVI 40** — `SVI`, SVI arrêtée (passerelle du VLAN) | supervision (PC-IT) | — | *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-SVI-DSW-1-SVI_50` | **DSW-1 / SVI 50** — `SVI`, SVI arrêtée (passerelle du VLAN) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_55` | **DSW-1 / SVI 55** — `SVI`, SVI arrêtée (passerelle du VLAN) | Wi-Fi personnel (dhcp-dns, intranet, web) | Wi-Fi personnel (dhcp-dns, intranet, web) | APP-WIFI, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_60` | **DSW-1 / SVI 60** — `SVI`, SVI arrêtée (passerelle du VLAN) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns, intranet); administration (PC-ADM1, PC-ADM2); boutiques (PC-SHOP-A, PC-SHOP-B, PC-SHOP-C, PC-SHOP-D) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns, intranet) | *APP-POSTES*, APP-WIFI, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_70` | **DSW-1 / SVI 70** — `SVI`, SVI arrêtée (passerelle du VLAN) | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_80` | **DSW-1 / SVI 80** — `SVI`, SVI arrêtée (passerelle du VLAN) | consultation (PC-SEC) | consultation (PC-SEC) | APP-VID, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_81` | **DSW-1 / SVI 81** — `SVI`, SVI arrêtée (passerelle du VLAN) | consultation (PC-SEC); parking (PC-SEC) | consultation (PC-SEC); parking (PC-SEC) | APP-PARK, APP-VID, *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | — | oui |
| `F-SVI-DSW-1-SVI_90` | **DSW-1 / SVI 90** — `SVI`, SVI arrêtée (passerelle du VLAN) | supervision (PC-IT) | — | *SONDE-IT* | VLAN retiré du trunk (pour les flux routés)<br>règle d'accès qui refuse tout le VLAN<br>panne de tous les hôtes du VLAN | X-SVI | non |
| `F-RTE-DSW-1-route_par_défaut` | **DSW-1 / route par défaut** — `ROUTE`, route par défaut retirée | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-NAT, *SONDE-IT* | coupure d'EDGE-1 ou du WAN<br>extinction de R-EDGE<br>toutes les règles NAT absentes | — | oui |
| `F-SVC-DSW-1-relais_DHCP` | **DSW-1 / relais DHCP** — `SERVICE`, relais DHCP arrêté | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web); Wi-Fi personnel (dhcp-dns) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web); Wi-Fi personnel (dhcp-dns) | APP-WIFI, LOG-SVC, *SONDE-IT* | DHCP de SRV-INFRA arrêté<br>règle d'accès qui refuse le DHCP<br>coupure d'ACC-SRV-INFRA | — | oui |
| `F-ACL-DSW-1-ACL_81_vers_80` | **DSW-1 / ACL 81 vers 80** — `ACL`, refus ajouté par erreur | consultation (PC-SEC) | consultation (PC-SEC) | APP-VID, CNT-ACL, *SONDE-IT* | service de destination arrêté<br>SVI arrêtée<br>erreur de l'application cliente | — | oui |
| `F-ACL-DSW-1-ACL_81_vers_70` | **DSW-1 / ACL 81 vers 70** — `ACL`, refus ajouté par erreur | parking (PC-SEC) | parking (PC-SEC) | APP-PARK, CNT-ACL, *SONDE-IT* | service de destination arrêté<br>SVI arrêtée<br>erreur de l'application cliente | — | oui |
| `F-ACL-DSW-1-ACL_personnel_intranet` | **DSW-1 / ACL personnel, intranet** — `ACL`, refus ajouté par erreur | Wi-Fi personnel (intranet) | Wi-Fi personnel (intranet) | APP-WIFI, CNT-ACL, *SONDE-IT* | service de destination arrêté<br>SVI arrêtée<br>erreur de l'application cliente | — | oui |
| `F-ACL-DSW-1-ACL_visiteurs_DHCP` | **DSW-1 / ACL visiteurs, DHCP** — `ACL`, refus ajouté par erreur | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web, AP-GUEST-B:dhcp, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:dhcp, AP-GUEST-A:web) | APP-WIFI, CNT-ACL, *SONDE-IT* | service de destination arrêté<br>SVI arrêtée<br>erreur de l'application cliente | — | oui |
| `F-OFF-DSW-2` | **DSW-2** — `EXTINCTION`, extinction | aucun | — | CNT-IF, *CTRL*, *SONDE-IT* | coupure du trunk (DSW-2 se tait aussi pour les sondes passant par lui ?) [à prédire, T-17]<br>aucune panne pour les usages (DSW-2 ne porte rien) | X-REDOND | non |

Exclus :

- `DELAI` sur TRUNK : trafic de contrôle seulement : sans effet métier, et une perte sur les BPDU a déplacé l'arbre dans LARGE (phase 3).
- `PERTE` sur TRUNK : trafic de contrôle seulement : sans effet métier, et une perte sur les BPDU a déplacé l'arbre dans LARGE (phase 3).
- `DEBIT` sur TRUNK : congestion entre switches exclue : perte de BPDU par saturation (LARGE phase 3).
- `TROU_NOIR` sur DSW-2 : à définir pour un switch de niveau 3 de secours (T-07) ; sans trafic en régime normal, aucune signature au-delà de l'extinction.

### Bordure

| ID | Vérité terrain : cible, objet, famille, mode | Usages touchés : conception | Usages touchés : VM | Mesures | Causes de même signature | Prérequis | VM |
|---|---|---|---|---|---|---|---|
| `F-CUT-WAN` | **WAN** — `COUPURE`, coupure franche | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | panne chez le fournisseur ou du service externe (hors candidats, HC-09)<br>extinction de R-EDGE<br>route de retour retirée | — | oui |
| `F-DLY-WAN` | **WAN** — `DELAI`, délai ajouté, 20 ms | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | même dégradation sur EDGE-1<br>dégradation chez le fournisseur ou lenteur du service externe (hors candidats) | — | oui |
| `F-LOSS-WAN` | **WAN** — `PERTE`, perte aléatoire, 5 % | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | — | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | même dégradation sur EDGE-1<br>dégradation chez le fournisseur ou lenteur du service externe (hors candidats) | X-CHARGE | non |
| `F-RATE-WAN` | **WAN** — `DEBIT`, débit plafonné sous la charge, à fixer avec le trafic des visiteurs (T-08) | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | même dégradation sur EDGE-1<br>dégradation chez le fournisseur ou lenteur du service externe (hors candidats) | — | oui |
| `F-CUT-EDGE-1` | **EDGE-1** — `COUPURE`, coupure franche | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | extinction de R-EDGE<br>route par défaut retirée de DSW-1<br>coupure du WAN | — | oui |
| `F-DLY-EDGE-1` | **EDGE-1** — `DELAI`, délai ajouté, 20 ms | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | même dégradation sur le WAN (signature identique vue de l'intérieur) | — | oui |
| `F-LOSS-EDGE-1` | **EDGE-1** — `PERTE`, perte aléatoire, 5 % | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | — | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | même dégradation sur le WAN (signature identique vue de l'intérieur) | X-CHARGE | non |
| `F-CUT-EDGE-2` | **EDGE-2** — `COUPURE`, coupure franche (route de secours) ; invisible par conception | aucun | — | CNT-IF, *SONDE-BORD* | aucune panne : invisible sans sonde de bordure (HC-10) | X-REDOND | non |
| `F-OFF-R-EDGE` | **R-EDGE** — `EXTINCTION`, extinction | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-IF, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | coupure d'EDGE-1 ou du WAN<br>route de retour retirée | — | oui |
| `F-NAT-R-EDGE-NAT_VLAN_31` | **R-EDGE / NAT VLAN 31** — `NAT`, règle de traduction retirée pour une source | paiement (POS-A) | paiement (POS-A) | APP-PAY, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | — | oui |
| `F-NAT-R-EDGE-NAT_VLAN_32` | **R-EDGE / NAT VLAN 32** — `NAT`, règle de traduction retirée pour une source | paiement (POS-B) | — | APP-PAY, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | X-HOTES | non |
| `F-NAT-R-EDGE-NAT_VLAN_33` | **R-EDGE / NAT VLAN 33** — `NAT`, règle de traduction retirée pour une source | paiement (POS-C) | — | APP-PAY, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | X-HOTES | non |
| `F-NAT-R-EDGE-NAT_VLAN_34` | **R-EDGE / NAT VLAN 34** — `NAT`, règle de traduction retirée pour une source | paiement (POS-D) | — | APP-PAY, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | X-HOTES | non |
| `F-NAT-R-EDGE-NAT_VLAN_50` | **R-EDGE / NAT VLAN 50** — `NAT`, règle de traduction retirée pour une source | Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web) | Wi-Fi visiteurs (AP-GUEST-A:web) | APP-WIFI, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | — | oui |
| `F-NAT-R-EDGE-NAT_VLAN_55` | **R-EDGE / NAT VLAN 55** — `NAT`, règle de traduction retirée pour une source | Wi-Fi personnel (web) | Wi-Fi personnel (web) | APP-WIFI, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | — | oui |
| `F-NAT-R-EDGE-NAT_SRV-INFRA` | **R-EDGE / NAT SRV-INFRA** — `NAT`, règle de traduction retirée pour une source | Wi-Fi personnel (web) | Wi-Fi personnel (web) | APP-WIFI, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | règle d'accès qui refuse la sortie de ce VLAN<br>SVI du VLAN arrêtée (mais l'interne marche encore)<br>panne du service externe (hors candidats) | — | oui |
| `F-RTE-R-EDGE-route_de_retour` | **R-EDGE / route de retour** — `ROUTE`, route de retour 10.20.0.0/16 retirée | paiement (POS-A, POS-B, POS-C, POS-D); Wi-Fi visiteurs (AP-GUEST-A:web, AP-GUEST-B:web); Wi-Fi personnel (web) | paiement (POS-A); Wi-Fi visiteurs (AP-GUEST-A:web); Wi-Fi personnel (web) | APP-PAY, APP-WIFI, CNT-NAT, *SONDE-BORD*, *SONDE-IT* | coupure d'EDGE-1 ou du WAN<br>extinction de R-EDGE<br>toutes les règles NAT absentes | — | oui |

Exclus :

- `DEBIT` sur EDGE-1 : les flux sortants de l'étude restent faibles (paiement, Web d'essai) : plafond non contraignant, comme L42 dans LARGE.
- `DELAI` sur EDGE-2 : aucun trafic sur la route de secours en régime normal : aucun effet observable.
- `PERTE` sur EDGE-2 : aucun trafic sur la route de secours en régime normal : aucun effet observable.
- `DEBIT` sur EDGE-2 : aucun trafic sur la route de secours en régime normal : aucun effet observable.

## Pilotes de la phase 4.3

Constats : [FAULT_PILOTS_4_3.md](FAULT_PILOTS_4_3.md).

| Pilote | Scénarios | But | À vérifier | Constat |
|---|---|---|---|---|
| P1 | `F-CUT-UP1-SW-IOT` | Panne de référence, déjà vue seule dans l'essai parking : la refaire sur la topologie intégrée | seul le parking est coupé ; le badge local ouvre toujours ; vidéo, paiement et Wi-Fi restent sains ; délai de détection par les rapports de position (2 s) | Conforme. Seul le parking tombe (commande en délai d'attente, 0 rapport de position au lieu de 8), badge local accepté ; les deux extrémités de UP1-SW-IOT se taisent pendant que siot-p1 reçoit encore : les compteurs localisent la panne sur ce lien (coupure ou VLAN 70 retiré). |
| P2 | `F-CUT-ACC-POS-A`, `F-OFF-POS-A` | Groupe ambigu hôte ≡ lien d'accès | hors G3, les deux signatures sont-elles identiques (paiement, compteurs du port de SW-COM-N) ? | Conforme pour les deux. Mêmes usages et mêmes interfaces muettes : les compteurs G2 ne séparent pas la coupure de l'extinction. Seul le journal de la caisse diffère (tentative en échec « No route to host » contre aucune tentative). |
| P3 | `F-OFF-SW-SEC`, `F-BH-SW-SEC` | Groupe ambigu extinction ≡ trou noir d'un switch d'accès | avec un trou noir OVS, la porteuse reste active : les compteurs d'entrée montent-ils sans sortie, et suffisent-ils à séparer les deux ? | Conforme pour les deux, et séparés par les compteurs G2 : l'extinction rend muets tous les ports de SW-SEC, le trou noir garde des entrées sans sortie (ssec-p1 18 paquets reçus, 0 émis). Erreurs différentes aussi : « No route to host » contre délai d'attente. |
| P4 | `F-VLAN-UP1-SW-SEC-VLAN_81` | Panne partielle d'un trunk : un seul VLAN | l'enregistrement vidéo (VLAN 80) continue pendant que la consultation et la commande de la barrière (VLAN 81) échouent | Conforme : la vidéo (VLAN 80) continue, consultation et commande (VLAN 81) échouent. PC-SEC et la SVI 81 émettent sans rien recevoir : le VLAN est retiré entre eux. |
| P5 | `F-SVC-SRV-INFRA-DHCP` | Panne de service, équipement allumé | les baux en cours (600 s) masquent-ils la panne ? un client qui redémarre échoue-t-il, et les journaux du relais le montrent-ils ? | Non conforme à la prédiction : le visiteur qui arrive sans adresse perd aussi DNS et Web ; le client qui garde son bail conserve DNS, intranet et Web, seul son renouvellement échoue. Le relais de DSW-1 transmet les requêtes, le serveur ne répond pas. Fiche corrigée : le Web visiteur requiert le bail. |
| P6 | `F-NAT-R-EDGE-NAT_VLAN_31` | Panne de couche 3 limitée à un usage | le paiement échoue (délai ou refus ?) pendant que le Web des visiteurs passe ; le compteur NAT du VLAN 50 continue à monter | Conforme : paiement en délai d'attente, aucune requête au service, compteur NAT du VLAN 31 à 0 pendant que la caisse émet et que la SVI 31 relaie ; Web visiteur et personnel intacts. |
| P7 | `F-LOSS-UP1-SW-SRV` | Dégradation sur un lien partagé par plusieurs usages | à 3 % de perte : reprises visibles dans la vidéo, la consultation et le DHCP ; seuil d'intensité utile à balayer (1, 3, 5 %) | Non conforme à la prédiction : seule la vidéo montre la perte (accusés au-delà de 0,15 s dans les 3 cycles, maximum 1 à 2 s, contre 0 dans les 4 fenêtres saines) ; consultation, DHCP, DNS et intranet passent. Fiche corrigée : à une requête par fenêtre, la perte ne touche que le flux continu ; X-CHARGE pour les autres. |
| P8 | `F-ACL-DSW-1-ACL_81_vers_70` | Erreur de configuration d'accès | la commande de la barrière est refusée (ICMP code 13 ?), la consultation vidéo depuis le même poste passe ; le compteur de la règle monte | Conforme : commande refusée (« No route to host », ICMP d'interdiction), consultation intacte, compteur de la règle +1 ; les rapports de position 70 vers 81 continuent, ce qui sépare ce refus d'une coupure côté IoT (P1). |

## Signaux à vérifier en pilote, par règle

- `R-ACC` : le compteur du port côté switch tombe-t-il à 0 en moins d'une fenêtre ? ; à 5 % de perte, combien de reprises applicatives avant échec (paiement, image, commande) ?
- `R-ACC-VID` : débit réel d'une caméra et de l'enregistrement (T-08) avant de fixer le plafond
- `R-HOTE` : l'extinction d'un pont OVS (AP) se distingue-t-elle de la coupure de son lien par les compteurs seuls ?
- `R-SVC` : le NVR arrêté renvoie-t-il un refus TCP (visible) ou un silence ? ; après l'arrêt du contrôleur IOT-GW, le badge local fonctionne-t-il toujours (attendu : oui) ?
- `R-UP1` : dans la VM, la coupure de UP1 isole tout le switch : les usages des autres zones restent-ils intacts ? ; avec X-REDOND, durée de reconvergence vue par les rapports de position du parking (période 2 s)
- `R-VLAN` : un seul VLAN coupé sur UP1-SW-SEC : la vidéo (80) continue-t-elle pendant que la consultation et la commande (81) échouent ?
- `R-UP2` : avec X-REDOND et X-CTRL, la disparition des BPDU sur un seul uplink de secours est-elle mesurable par fenêtre ?
- `R-TRUNK` : avec X-REDOND, quel uplink de secours se met à porter le contrôle (prédiction T-17) ?
- `R-EDGE2` : avec X-SONDE-BORD, la sonde vers 10.255.0.6 suffit-elle à voir la coupure ?
- `R-EDGE1` : le NAT garde-t-il ses entrées de suivi après une coupure courte ?
- `R-WAN` : à 5 % de perte, le paiement HTTP réussit-il avec reprises TCP (délai) ou échoue-t-il ?
- `R-NAT` : le compteur de la règle NAT restante continue-t-il à monter pour les autres VLAN ? ; le paiement échoue-t-il par délai d'attente ou par refus ?
- `R-ROUTE` : une route de retour absente se voit-elle à R-EDGE (paquets sortants sans réponse) dans les compteurs ?
- `R-SVI` : une SVI arrêtée renvoie-t-elle un ICMP d'inaccessibilité aux clients, ou rien ? ; les échanges commutés dans le même VLAN (vidéo 80) continuent-ils quand la SVI 80 est arrêtée ?
- `R-ACL` : le refus produit-il un ICMP code 13 visible côté client, comme le refus visiteur de l'essai Wi-Fi ?
- `R-DSW1` : dans la VM, l'extinction de DSW-1 arrête tout : utile seulement comme contrôle d'extrémité ; la bascule demande X-REDOND
- `R-DSW2` : avec X-SUP, la sonde vers 10.20.90.3 est-elle le seul signal ?

## Mesures

| ID | Mesure | Disponibilité | Usage par le diagnostic |
|---|---|---|---|
| `APP-PAY` | Résultat et délai du paiement (journal de la caisse, journal du service) | VM, déjà collectée | oui |
| `APP-VID` | Accusés du NVR, images enregistrées, âge de la dernière image consultée | VM, déjà collectée | oui |
| `APP-PARK` | Accusé, confirmation par le capteur, âge des rapports de position | VM, déjà collectée | oui |
| `APP-WIFI` | Bail DHCP, réponse DNS et résultat HTTP des clients Wi-Fi | VM, déjà collectée | oui |
| `APP-POSTES` | Résultats DNS et HTTP des postes d'administration et des boutiques | extension | oui |
| `CNT-IF` | Compteurs de paquets et d'octets par interface et par port OVS (G2) | VM, déjà collectée | oui |
| `CNT-NAT` | Compteurs des règles NAT de R-EDGE | VM, déjà collectée | oui |
| `CNT-ACL` | Compteurs des règles d'accès des SVI de DSW-1 | VM, déjà collectée | oui |
| `LOG-SVC` | Journaux des services : DHCP et DNS de SRV-INFRA, relais de DSW-1, serveurs Web | VM, déjà collectée | oui |
| `SONDE-IT` | Sondes ICMP de PC-IT vers la gestion (VLAN 90), les passerelles et les hôtes (E-05) | extension | oui |
| `SONDE-BORD` | Sondes vers les adresses de bordure de R-EDGE et des DSW (HC-10) | extension | oui |
| `SONDE-2` | Seconde source de sondes, hors exploitation (HC-11) | extension | oui |
| `CTRL` | Trafic de contrôle par port : BPDU, annonces de passerelle (HSRP ou équivalent) | extension | oui |
| `CAPTURE` | Captures aux points d'observation | VM, déjà collectée | dérivées seulement |
