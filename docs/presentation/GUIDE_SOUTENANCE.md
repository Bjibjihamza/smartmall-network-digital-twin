# SmartMall — guide de la démonstration de soutenance

Pour le présentateur. La démonstration se place entre la diapositive 19 et la diapositive 20 et dure environ 6 minutes. Le texte à dire à chaque étape et sa consigne de secours sont dans [`SOUTENANCE_SCRIPT.md`](SOUTENANCE_SCRIPT.md), généré depuis le script de la présentation. Ce même texte s'affiche dans la fenêtre présentateur, jamais sur l'écran projeté.

Deux présentations existent :
- `P` ouvre la **Soutenance** : 11 étapes, plus un rejeu de secours de 3 étapes.
- La **Visite complète** (53 séquences) s'ouvre depuis la carte (`M`, bouton « Visite complète ») ou par l'adresse `#presentation=visite`. Elle sert aux questions.

## Avant la soutenance

1. La veille, faire un cycle complet : `.\smartmall.ps1 -Regie`, D01 à D11, puis `.\smartmall.ps1 -Arreter`. Ce dernier doit afficher « namespaces et bridges restants : 0 0 ».
2. Le jour même, 10 à 15 minutes avant la diapositive 19 :
   - démarrer la VM, puis lancer `.\smartmall.ps1 -Regie` ;
   - dans le navigateur, appuyer sur `P` pour arriver sur D01, puis sur `F` pour le plein écran ;
   - ouvrir la fenêtre présentateur sur l'écran du portable avec `N` ;
   - laisser l'application derrière le diaporama et passer de l'un à l'autre avec `Alt+Tab`.
3. Avant de quitter le diaporama, ouvrir « Vérifications avant le direct » dans la fenêtre présentateur. Le même résumé figure au bas de la carte (`M`). Ces vérifications sont lues sur le serveur toutes les 4 s, sans rien modifier :
   - ✓ : vérifié ;
   - ✕ : en échec ;
   - ! : à surveiller (par exemple une alerte dans les dernières fenêtres) ;
   - ? : pas encore vérifié. Une seule fenêtre reçue, par exemple, ne prouve pas que les fenêtres avancent.

   Partir en direct seulement quand les sept lignes sont ✓ : connexion, observations à jour, fenêtres qui avancent, panne non injectée, verdicts récents, régie disponible, rejeu de secours.

## Commandes

| Touche | Effet |
|---|---|
| `Page suiv.` / `Page préc.` | Étape suivante ou précédente. Ces touches ne font jamais passer de D11 au rejeu de secours |
| `Alt+1` … `Alt+4` | Jumeau (D01), services (D03), direct (D07), rejeu de secours (R1) |
| `M` | Carte : les étapes, le rejeu de secours, les séquences pour les questions, les vérifications |
| `N` | Fenêtre présentateur. En soutenance, aucune note ne s'affiche sur l'écran projeté |
| `R` | Reprendre le cadrage de l'étape après une exploration à la souris |
| `F` | Plein écran ; si le navigateur le refuse, utiliser `F11` |
| `P` | Quitter : l'interface normale revient, et la session de la VM continue |

La fenêtre présentateur offre aussi Précédent, Suivant, Reprendre et « Passer au rejeu de secours ».

## Les étapes

| Code | Étape | À l'écran | Le présentateur |
|---|---|---|---|
| D01 | Le centre commercial | Bâtiment 3D, zones | parle |
| D02 | Du bâtiment au réseau | SW-SEC en 3D et en 2D, émulé ou conception | parle |
| D03 | Paiement : traduction d'adresse | Essai enregistré : 10.20.31.10 → 198.51.100.2 sur R-EDGE | parle |
| D04 | Paiement confirmé | Essai enregistré : service accepté, caisse confirmée | parle |
| D05 | Parking : réseau coupé | Essai enregistré : ouverture locale malgré la coupure | parle |
| D06 | Vidéosurveillance | Essai enregistré : image par SW-SEC, même empreinte de bout en bout | parle |
| D07 | Le réseau en direct | Direct : données à jour, aucune panne détectée | vérifie, puis parle |
| D08 | Injection de panne | Régie : « Injecter SW-SEC » entouré | **clique « Injecter SW-SEC »** |
| D09 | Détection | Première alerte, hypothèses classées | attend, lit |
| D10 | Localisation et impact | Classement des causes ; mesures non reçues sous le verdict | lit |
| D11 | Rétablissement et bilan du cycle | Régie : « Rétablir » entouré ; puis verdict de la dernière fenêtre (sans alerte ou en alerte) et les trois délais de ce cycle | **clique « Rétablir »**, conclut, revient au diaporama |

La présentation n'envoie jamais d'action à la VM. Seuls les deux clics dans la régie agissent, et c'est le présentateur qui les fait. Pendant la présentation, la régie tient sur une ligne en haut des vues. Le bouton à droite de cette ligne ouvre la carte complète (suspendre, arrêter).

La barre du bas annonce toujours la nature de ce qui est montré :
- « Essai enregistré » ;
- « Trajet prévu · illustratif » ;
- « Rejeu enregistré · pas le direct » ;
- l'état observé en direct.

Pendant une attente en direct, la barre affiche l'échéance estimée de la prochaine fenêtre. Ce chiffre vient du serveur : fin de la dernière fenêtre, plus une période, plus le délai de publication. C'est une estimation, pas une barre de progression.

## Ce qu'il ne faut pas annoncer

- Ne pas annoncer SW-SEC au rang 1 avant qu'il ne s'affiche. Dans les cycles mesurés, la première fenêtre en alerte a souvent classé autre chose en tête : le NAT de R-EDGE, le flux vidéo de CAM-ENTREE ou une ACL de DSW-1.
- Ne pas dire « réseau sain » : dire « aucune panne détectée, sur les mesures disponibles ».
- Une mesure indisponible est cohérente avec la panne, mais elle ne prouve pas à elle seule qu'un service est tombé.

## Incidents

| Situation | Ce que montre l'écran | Que faire |
|---|---|---|
| VM indisponible avant la soutenance | Vérifications : connexion ✕ ; le lanceur annonce le rejeu seul | Jouer D01 à D06, puis `Alt+4` pour R1 à R3, en annonçant le rejeu |
| Données périmées ou flux interrompu | Barre en rouge : « Données périmées… » ou « Flux interrompu : ne rien conclure » | Ne pas injecter. Attendre une fenêtre ; si rien ne vient, `Alt+4` |
| Alerte en cours avant l'injection | D07 : « fenêtre n° … en alerte » | Attendre une fenêtre sans alerte (16 s) avant d'injecter |
| Détection tardive | D09 : « Pas encore d'alerte depuis l'injection · 1 fenêtre reçue », puis en rouge « Pas d'alerte après 2 fenêtres reçues depuis l'injection » | Pendant la première fenêtre, expliquer les fenêtres de 16 s. Quand la barre passe au rouge : le dire tel quel, rétablir, puis `Alt+4` |
| Première hypothèse inattendue | D09 : une autre cause au rang 1 | C'est attendu : expliquer la différence entre détection et localisation |
| SW-SEC pas au rang 1 | D10 : « Panne injectée pas encore classée 1re · fenêtre n° … » | Le dire, montrer s'il figure dans le Top-3 et à quel rang (ou qu'il n'y figure pas), rappeler que le modèle classe sans certitude, puis rétablir |
| Alerte persistante au bilan | D11 : « … · fenêtre n° … en alerte », sans coche | Attendre la fenêtre suivante ; si l'alerte persiste, le dire tel quel et conclure sans annoncer de retour à la normale |
| Rétablissement pas encore visible | D11 : « Fait à … · pas encore de fenêtre sans alerte » | Normal pendant 30 s environ : la fenêtre du rétablissement peut encore alerter |
| Rétablissement non confirmé | Régie : « Rétablir : non confirmé par la VM » ou « échec » | Cliquer de nouveau « Rétablir ». S'il n'est toujours pas confirmé, ouvrir la régie complète et choisir « Arrêter » (avec confirmation), qui démonte le réseau émulé. En dernier recours, lancer `.\smartmall.ps1 -Arreter` dans le terminal |
| Serveur injoignable | « Serveur injoignable » | Relancer `.\smartmall.ps1 -Regie` (ou `-Mode rejeu`), puis `P` et `Alt+4` |

**Comportement vérifié de la régie.** « Rétablir » est envoyé à la VM au moment du clic, par SSH. Il n'est jamais mis en attente pour plus tard :
- si la VM ne répond pas, l'action échoue et le dit ;
- si la VM l'applique sans que son journal le confirme dans les 10 s, l'action reste « non confirmée ».

La régie ne considère la panne comme levée que lorsque le journal de la VM l'a confirmé. Tant que ce n'est pas le cas, « Rétablir » reste disponible.

## Rejeu de secours

Pour passer au rejeu de secours, utiliser `Alt+4`, le bouton de la fenêtre présentateur ou la carte. Ces étapes rejouent les trois fenêtres enregistrées de la même panne de SW-SEC : avant la panne, pendant, après le rétablissement. La barre affiche « Rejeu enregistré · pas le direct », et la fenêtre présentateur affiche « REJEU ».

Phrase d'annonce : « Le direct n'est pas disponible ; je montre le même scénario enregistré sur la VM. Le modèle tourne maintenant sur ces fenêtres, mais le réseau, lui, ne tourne pas. »

Si la panne était injectée au moment du passage au rejeu :
- la barre affiche « VM : panne SW-SEC encore injectée » ;
- la régie reste visible ;
- il faut cliquer « Rétablir » : la VM n'est jamais laissée en panne en silence.

## Après la soutenance

1. Laisser la session tourner pour les questions. Les séquences utiles sont dans la carte, rubrique « Pour les questions » :
   - le périmètre émulé ;
   - le VLAN du paiement ;
   - la commande distante du parking ;
   - le routage vidéo ;
   - les causes indiscernables ;
   - le diagnostic à l'aveugle et la vérité terrain ;
   - le modèle.
2. À la fin, lancer `.\smartmall.ps1 -Arreter` et vérifier qu'il affiche « namespaces et bridges restants : 0 0 ».
