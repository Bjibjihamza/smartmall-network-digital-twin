# Journal des décisions

**Objectif :** garder la trace de chaque décision prise pendant l'étude, avec sa justification et sa
source. Une décision n'est jamais réécrite : si elle change, une nouvelle entrée la remplace et
pointe vers l'ancienne.

**Format d'une entrée :** identifiant, date, décision, justification, source ou question liée,
statut (en vigueur · remplacée par D-xxx).

---

## D-001 : LARGE est gelé et sert de point de départ

- **Date :** 4 décembre 2026.
- **Décision :** le dataset LARGE (`data/processed/dataset-large-phase4c-final`) et tous les
  résultats P4 à P8 restent inchangés. Ils servent de référence de comparaison pour SmartMall
  Enterprise.
- **Justification :** ces données sont validées (225/225 expériences acceptées), leurs limites sont
  mesurées, et les résultats publiés en dépendent.
- **Source :** [`LARGE_DATASET_REVIEW.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_DATASET_REVIEW.md).
- **Statut :** en vigueur.

## D-002 : étudier avant de générer

- **Date :** 4 décembre 2026.
- **Décision :** aucune nouvelle campagne n'est lancée avant que la conception de SmartMall
  Enterprise couvre tous les axes de la revue de LARGE. Le temps d'étude n'est pas une contrainte.
- **Justification :**
  - une campagne qui ne corrige qu'une partie des axes produirait un deuxième dataset à corriger ;
  - l'objectif est un dataset crédible, sans biais connu et le plus complet possible.
- **Source :** demande du porteur du projet, 4 décembre 2026.
- **Statut :** en vigueur.

## D-003 : un centre d'étude dédié

- **Date :** 4 décembre 2026.
- **Décision :** l'étude est menée dans `docs/enterprise_study/`, avec 4 pages vivantes :
  - état de l'art ;
  - questions de recherche ;
  - décisions ;
  - backlog d'étude.

  Le plan d'exécution sera un document séparé, écrit après l'étude.
- **Justification :** séparer ce qui est étudié, ce qui est décidé et ce qui sera exécuté. Chaque
  choix reste traçable.
- **Statut :** en vigueur.

## D-004 : la maquette Cisco est une référence, pas une contrainte

- **Date :** 4 décembre 2026.
- **Décision :** la maquette Cisco v3 et son cahier des charges sont la **référence** de conception
  de SmartMall Enterprise. La topologie peut s'en écarter, à trois conditions :
  1. chaque écart important est numéroté (E-xx) et justifié ;
  2. les faits documentés sont séparés des déductions et des hypothèses de conception ;
  3. chaque écart est validé individuellement ; ce principe n'en valide aucun d'avance.
- **Justification :**
  - l'objectif du centre est un dataset crédible et sans biais connu ;
  - reproduire la maquette strictement à l'identique recopierait deux défauts de LARGE : peu de
    cibles par rôle, et un switch de secours sans trafic
    ([`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §5 et §6,
    [`TARGET_CATALOG.md`](TARGET_CATALOG.md) §6).
- **Conséquences :**
  - l'option A (reproduction stricte) est écartée comme contrainte ;
  - Q-01 et Q-20 sont tranchées sur le principe ;
  - garder un noyau Cisco extractible reste une **recommandation**
    ([`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) §6), pas une partie de cette décision.
- **Source :** consigne du porteur du projet du 4 décembre 2026 : « La maquette Cisco sert de
  référence et tu peux t'en écarter ».
- **Questions liées :** Q-01, Q-20.
- **Statut :** en vigueur.

## D-005 : périmètre fonctionnel retenu pour l'étude

- **Date :** 4 décembre 2026.
- **Décision :** SmartMall Enterprise couvre les usages suivants :
  - **commerce :** 4 boutiques réparties sur 2 galeries ;
  - **encaissement :** 1 caisse par boutique, et un service de paiement externe simulé, partagé par
    les 4 caisses ;
  - **vidéo :** 3 caméras, avec enregistrement central et consultation depuis le poste de sécurité ;
  - **parking :** une barrière à commande locale par badge, avec commande distante et retour de
    position via la passerelle IoT ;
  - **Wi-Fi :** 2 bornes pour les visiteurs, et un accès distinct pour le personnel.
- **Justification :** ces choix fixent ce que le réseau doit permettre avant de fixer les pannes et
  le trafic. Ils reprennent les zones du CDC Cisco et les écarts E-01 et E-04, désormais retenus.
- **Conséquences :**
  - [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) passe en v1 ;
  - le périmètre filaire est inchangé : 80 éléments, 77 candidats. Les équipements du parking autres
    que IOT-GW restent locaux au contrôleur ;
  - Q-21 est tranchée pour l'emplacement de l'enregistreur (central) ; son débit reste ouvert.
- **Ce qui reste une hypothèse :** le poste de commande de la barrière (PC-SEC) et le retour de
  position périodique (HC-12).
- **Source :** consigne du porteur du projet, 4 décembre 2026.
- **Statut :** en vigueur.
