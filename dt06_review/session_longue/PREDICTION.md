# Prédiction écrite avant l'événement (13/12/2026, 22:21 UTC)

Session de référence lancée à 22:20:36 (début du collecteur), sans injection, collecteur inchangé.

- Première image de CAM-ENTREE : 22:20:31.886 (journal de la caméra).
- La caméra du collecteur s'arrête après `COUNT = 4000` images (`scripts/enterprise_campaign.py`, appel de `cam_camera.py`).
- Intervalle effectif mesuré dans la session précédente : 2258,6 s pour 3999 intervalles, soit 0,5648 s.
- Prédiction : dernière image vers **22:58:10 UTC** (± 30 s), puis plus aucune image, NVR figé, âge de la consultation PC-SEC croissant, flux CONSULTATION:PC-SEC en échec, alerte persistante avec score proche de 1.
- Si la caméra continue au-delà de 22:59, l'explication est infirmée.
