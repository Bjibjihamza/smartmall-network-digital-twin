# Mode soutenance — validation

Validation du 15 décembre 2026, sur l'application réelle et la VM SmartMall-Enterprise. Le pipeline scientifique est inchangé : modèle, seuil, variables, jeu de données, inférence, durée des fenêtres.

## Tests

| Suite | Résultat |
|---|---|
| JavaScript (`node --test tests/js/`), dont `enterprise_defense.test.js` | 94/94 |
| Python (`python -m unittest discover -s tests`) | 247/247 |

## Contrôle visuel

Les étapes D01 à D12 et R1 à R3 ont été inspectées à 1280×720 et à 1920×1080.

Limite connue à 1280×720 : quand les causes s'étendent de DSW-1 à SW-SEC, la moitié 2D est trop étroite pour tout montrer à une taille lisible. Le badge de SW-SEC peut alors être coupé au bord droit. Le même badge reste visible dans la vue 3D et dans la liste des hypothèses.

## Répétitions en direct

Les durées de parole ont été simulées par un pilote automatique : 20 à 35 s par étape, comme dans le script. Les attentes en direct, elles, sont réelles.

| Répétition | Résolution | Durée totale | Première alerte | Rang 1 à la première alerte | Panne injectée classée 1re | Rétablissement → fenêtre sans alerte |
|---|---|---|---|---|---|---|
| 1 | 1280×720 | 5 min 30 s | 16,9 s | SW-SEC éteint | 16,9 s (même fenêtre) | 30,7–30,8 s |
| 2 | 1920×1080 | 5 min 22 s | 7,8 s | NAT de R-EDGE | 23,8–23,9 s (fenêtre suivante) | 29,1–29,2 s |

Les délais sont ceux du panneau de l'application : de la fin de l'application de la commande sur la VM à la réception de la fenêtre.

La répétition 2 montre le cas « détection d'abord, localisation ensuite » : la première fenêtre en alerte a placé une autre cause en tête. Le résultat est affiché tel quel.

## Rejeu de secours forcé

Déroulé, à 1280×720 :
1. Injection de la panne en direct.
2. Passage au rejeu avec `Alt+4`, la panne toujours injectée.
3. La barre affiche « Rejeu enregistré · pas le direct » et « SW-SEC encore injectée : Rétablir dans la régie ». La régie reste visible.
4. Clic sur « Rétablir » : appliqué sur la VM en 0,8 s, et confirmé dans la page en moins de 5 s.
5. Lecture de R1, R2 et R3.

Une première tentative avait révélé un défaut : après le rétablissement, la régie affichait un état inconnu. Ce défaut est corrigé.

## Fin propre

`.\smartmall.ps1 -Arreter` affiche : « namespaces et bridges restants : 0 0 ».
