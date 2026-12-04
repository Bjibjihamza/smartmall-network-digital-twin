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
- **Source :** [`LARGE_DATASET_REVIEW.md`](../large/LARGE_DATASET_REVIEW.md).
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
