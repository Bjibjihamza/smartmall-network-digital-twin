# SmartMall — script de la démonstration de soutenance

Généré depuis `viewer/enterprise/presentation_script.js` par `node scripts/build_presentation_docs.js`. Touche P : soutenance ; adresse d'une étape : `#presentation=<code>` (par exemple `#presentation=D07`). Les textes « À dire » sont ceux de la fenêtre présentateur ; ils ne s'affichent jamais sur l'écran projeté.

| Code | Étape | Contenu | Vue | Régie / observé |
|---|---|---|---|---|
| D01 | Le centre commercial | jumeau numérique · cadrage vue générale | 3D |  |
| D02 | Du bâtiment au réseau | jumeau numérique · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE · fiche SW-SEC | combinée |  |
| D03 | Paiement : traduction d'adresse | essai enregistré Paiement, étape 3 | 3D |  |
| D04 | Paiement confirmé | essai enregistré Paiement, étape 4 | 3D |  |
| D05 | Parking : réseau coupé | essai enregistré Parking, étape 2 | 3D |  |
| D06 | Vidéosurveillance | essai enregistré Vidéosurveillance, étape 5 | 3D |  |
| D07 | Le réseau en direct | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | observé : données à jour |
| D08 | Injection de panne | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | **régie** : Injecter SW-SEC |
| D09 | Détection | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | observé : première alerte après l'injection |
| D10 | Localisation et impact | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | observé : cause injectée au rang 1 |
| D11 | Rétablissement | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | **régie** : Rétablir |
| D12 | Bilan du cycle | direct · cadrage vue générale · 2D cadrée sur SW-SEC, PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | combinée | observé : délais du cycle et dernière fenêtre |
| R1 | Rejeu : avant la panne | rejeu « Parcours complet », fenêtre 1 | combinée |  |
| R2 | Rejeu : la panne | rejeu « Parcours complet », fenêtre 2 | combinée |  |
| R3 | Rejeu : après le rétablissement | rejeu « Parcours complet », fenêtre 3 | combinée |  |

## 1. Le jumeau numérique

**D01 · Le centre commercial**

- À dire : Voici le jumeau numérique du centre commercial que nous avons conçu : le bâtiment, ses zones et son accès Internet simulé. C'est la même infrastructure que dans Packet Tracer, vue comme un bâtiment.
- À faire : Laisser la vue ; au besoin, montrer une zone à la souris.

**D02 · Du bâtiment au réseau**

- À dire : Un même équipement existe dans les deux vues : SW-SEC, le switch du poste de sécurité, ici dans le bâtiment et là dans la topologie. Trait plein : émulé et mesuré dans la VM ; pointillé : conception seulement, jamais vu par le modèle. Retenez SW-SEC.
- À faire : Montrer SW-SEC à gauche puis à droite.

## 2. Services métier

**D03 · Paiement : traduction d'adresse**

- À dire : Essai enregistré le 5 décembre, rejoué avec ses captures. La transaction de la caisse POS-A sort par R-EDGE : avant le routeur, l'adresse source est 10.20.31.10 ; après, 198.51.100.2. Le compteur de la règle NAT passe de 0 à 1.
- À faire : Laisser l'étape se jouer ; « Voir la preuve » seulement si on vous la demande.

**D04 · Paiement confirmé**

- À dire : Suite du même essai enregistré : le service de paiement externe reçoit la requête depuis l'adresse traduite, l'accepte, et la caisse confirme avec la même référence. Le service fonctionne de bout en bout.
- À faire : Laisser l'étape se jouer.

**D05 · Parking : réseau coupé**

- À dire : Essai enregistré : la liaison du parking vers le réseau est coupée. PC-SEC ne joint plus la passerelle IoT, mais un badge autorisé ouvre quand même la barrière : l'automatisme est local. La supervision à distance revient avec le réseau.
- À faire : Laisser l'étape se jouer.

**D06 · Vidéosurveillance**

- À dire : Essai enregistré : l'image de la caméra d'entrée passe par SW-SEC, la distribution et la salle serveurs jusqu'à l'enregistreur, puis le poste de sécurité la consulte. Même empreinte à la caméra, au NVR et à PC-SEC. Ce chemin passe par SW-SEC : c'est lui que nous allons arrêter, en direct.
- À faire : Laisser l'étape se jouer ; l'empreinte reste dans « Voir la preuve ».

## 3. Diagnostic en direct

**D07 · Le réseau en direct**

- À dire : À partir d'ici, c'est le direct. Toutes les 16 secondes, la VM envoie une fenêtre de mesures et le modèle la diagnostique. Il ne voit que ces mesures, jamais mes clics dans la régie. Aucune panne détectée pour l'instant, sur les mesures disponibles.
- À faire : Vérifier « Données à jour » et une fenêtre sans alerte avant de continuer.
- Si besoin : Données périmées, flux interrompu ou alerte en cours : attendre une fenêtre ; si rien ne vient, passer au rejeu de secours (Alt+4).

**D08 · Injection de panne** · *régie : Injecter SW-SEC*

- À dire : J'éteins SW-SEC depuis la régie. C'est mon clic qui le fait, la présentation ne le fera jamais à ma place.
- À faire : Cliquer « Injecter SW-SEC » dans la régie, puis attendre « appliquée ».
- Si besoin : Refusée ou non confirmée : lire le message de la régie ; sans confirmation, ne pas conclure et passer au rejeu (Alt+4).

**D09 · Détection**

- À dire : Une fenêtre est jugée anormale : c'est la détection. Identifier la cause est une autre tâche. La première hypothèse peut viser autre chose que SW-SEC ; explication possible, non démontrée : la panne ne couvre qu'une partie de cette fenêtre. On la lit telle quelle.
- À faire : Attendre la première alerte ; lire les hypothèses telles qu'elles sont.
- Si besoin : La barre signale « Pas d'alerte après 2 fenêtres reçues depuis l'injection » : le dire tel quel, rétablir, puis passer au rejeu (Alt+4).

**D10 · Localisation et impact**

- À dire : Le modèle classe les causes candidates. Lire le classement tel qu'il est affiché : SW-SEC y figure ou non, à un rang ou à un autre. Les mesures qui n'arrivent plus, vidéo et consultation par exemple, sont cohérentes avec la panne, mais une mesure absente ne prouve pas à elle seule qu'un service est tombé.
- À faire : Lire le Top-3 et les mesures non reçues ; ne rien annoncer avant que ce soit affiché.
- Si besoin : SW-SEC pas au rang 1 : le dire, montrer s'il figure dans le Top-3 et à quel rang (ou qu'il n'y figure pas), rappeler que le modèle classe sans certitude, puis rétablir.

**D11 · Rétablissement** · *régie : Rétablir*

- À dire : Je demande le rallumage de SW-SEC ; la régie dit quand la VM l'a appliqué. La fenêtre qui contient le rétablissement peut encore donner une alerte ; on attend les suivantes.
- À faire : Cliquer « Rétablir » dans la régie, puis suivre les fenêtres suivantes.
- Si besoin : Rétablissement non confirmé : cliquer de nouveau « Rétablir » ; s'il reste non confirmé, « Arrêter » démonte le réseau émulé.

**D12 · Bilan du cycle**

- À dire : Lire le verdict de la dernière fenêtre tel qu'il est : sans alerte, aucune panne détectée à nouveau, sur les mesures disponibles ; encore en alerte, le dire. Voici les délais mesurés de ce cycle. Je reviens à la présentation pour conclure.
- À faire : Montrer les délais du cycle, puis revenir au diaporama (Alt+Tab).
- Si besoin : La barre indique « fenêtre n° … en alerte » : attendre la fenêtre suivante ; si l'alerte persiste, le dire tel quel et conclure sans annoncer de retour à la normale.

## 4. Secours : rejeu enregistré

**R1 · Rejeu : avant la panne**

- À dire : Le direct n'est pas disponible : je montre le même scénario enregistré sur la VM pendant la campagne d'essais. Le modèle tourne maintenant sur ces fenêtres, mais le réseau, lui, ne tourne pas. Première fenêtre : pas d'alerte.
- À faire : Annoncer clairement le rejeu.

**R2 · Rejeu : la panne**

- À dire : Fenêtre enregistrée pendant la panne de SW-SEC : alerte, puis les hypothèses classées par le modèle.
- À faire : Lire les hypothèses affichées.

**R3 · Rejeu : après le rétablissement**

- À dire : Fenêtre enregistrée après le rétablissement : plus d'alerte, sur les mesures disponibles. Fin du rejeu, retour à la présentation.
- À faire : Revenir au diaporama.

## Pour les questions

Depuis la carte (touche M), ces séquences de la visite complète :

- Périmètre émulé (`#presentation=2.5`)
- Paiement : VLAN sur le trunk (`#presentation=3.16`)
- Parking : commande distante (`#presentation=3.10`)
- Vidéo : routage par DSW-1 (`#presentation=3.24`)
- Causes indiscernables (`#presentation=4.6`)
- Diagnostic à l'aveugle (`#presentation=4.7`)
- La vérité terrain (`#presentation=4.8`)
- Le modèle (`#presentation=4.1`)
