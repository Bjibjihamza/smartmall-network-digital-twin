# Dataset Enterprise, phase 5.2

522 essais, 1 566 fenêtres, deux niveaux d'activité (T1, T2), partitions figées (entraînement, test A, test B).
Rapport, contrôles de qualité, versions et réserves : [`docs/enterprise_study/DATASET_5_2.md`](../../../docs/enterprise_study/DATASET_5_2.md).

- `entrees.jsonl.gz` : entrées du modèle, une ligne par fenêtre, sans étiquette
- `verite.jsonl.gz` : vérité terrain des mêmes fenêtres, même ordre (partie, profil, étiquette, scénario,
  `retablissement_effectif`)
- `essais.jsonl`, `qualite.json`, `evaluation.json.gz`, `campagne/` (journal des tentatives, manifeste, fin)
- `brut/` : une archive `.tar.xz` par essai ; `python scripts/dataset_5_2.py restore <dossier>/campagne` les restitue

Ne pas prendre comme saines les 6 fenêtres rétablies où `retablissement_effectif` vaut `false`.
