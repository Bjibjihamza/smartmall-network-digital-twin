# SmartMall — carte de la présentation

Généré depuis `viewer/enterprise/presentation_script.js` par `node scripts/build_presentation_docs.js`. 5 chapitres, 53 séquences. Adresse d'une séquence : `#presentation=<chapitre>.<séquence>`.

Une séquence marquée **régie** attend un clic du présentateur dans la régie ; la présentation ne l'envoie jamais. Une séquence marquée **observé** affiche ce qui s'est réellement passé dans la session en cours, sans le provoquer.

## 1. Découverte du Digital Twin

| N° | Séquence | Vue | Ce qui est montré | Régie / observé |
|---|---|---|---|---|
| 1.1 | Le centre commercial | 3D | cadrage vue générale |  |
| 1.2 | Les zones fonctionnelles | 3D | cadrage vue générale · panneau Infrastructure |  |
| 1.3 | Un équipement et sa fiche | 3D | fiche SW-SEC |  |
| 1.4 | Emplacement et connexions | combinée | fiche SW-SEC |  |

## 2. Infrastructure réseau

| N° | Séquence | Vue | Ce qui est montré | Régie / observé |
|---|---|---|---|---|
| 2.1 | La topologie générale | 2D |  |  |
| 2.2 | Organisation hiérarchique | 2D | fiche DSW-1 |  |
| 2.3 | Bordure, distribution et accès | 2D | 2D cadrée sur SRV-EXTERNAL, R-ISP, R-EDGE, DSW-1, DSW-2, SW-COM-N, SW-SEC · fiche R-EDGE |  |
| 2.4 | Liens principaux et de secours | 2D | fiche DSW-2 · toutes les connexions |  |
| 2.5 | Conception et périmètre émulé | 2D | fiche PC-ADM1 · légende |  |
| 2.6 | Du schéma au bâtiment | combinée | fiche SW-COM-N |  |

## 3. Services métier

| N° | Séquence | Vue | Ce qui est montré | Régie / observé |
|---|---|---|---|---|
| 3.1 | Parking · la zone | 3D | cadrage Parking et IoT |  |
| 3.2 | Parking · le lecteur de badge | 3D | trajet prévu « Parking », étape 1 : Lecteur, barrière et capteur · fiche BADGE-PARKING |  |
| 3.3 | Parking · barrière et capteur | 3D | trajet prévu « Parking », étape 1 : Lecteur, barrière et capteur · fiche DOOR-PARKING |  |
| 3.4 | Parking · fonctionnement local | 3D | trajet prévu « Parking », étape 2 : Reliés en local à IOT-GW |  |
| 3.5 | Parking · la passerelle IoT | combinée | fiche IOT-GW |  |
| 3.6 | Parking · commande distante prévue | 3D | trajet prévu « Parking », étape 3 : Commande distante depuis PC-SEC |  |
| 3.7 | Parking · retour de position prévu | 3D | trajet prévu « Parking », étape 4 : Retour de position |  |
| 3.8 | Parking · essai : réseau coupé | 3D | essai enregistré Parking, étape 1 |  |
| 3.9 | Parking · essai : ouverture locale | 3D | essai enregistré Parking, étape 2 |  |
| 3.10 | Parking · essai : commande distante | 3D | essai enregistré Parking, étape 4 |  |
| 3.11 | Parking · essai : résultat | 3D | essai enregistré Parking, étape 5 |  |
| 3.12 | Paiement · la caisse POS-A | 3D | trajet prévu « Caisse », étape 1 : La caisse au comptoir |  |
| 3.13 | Paiement · la connexion au réseau | 3D | trajet prévu « Caisse », étape 2 : Le câble vers le switch |  |
| 3.14 | Paiement · vers la distribution | 3D | trajet prévu « Caisse », étape 3 : Deux uplinks vers la distribution |  |
| 3.15 | Paiement · trajet prévu | 3D | trajet prévu « Caisse », étape 4 : Le paiement vers le service externe |  |
| 3.16 | Paiement · essai : le VLAN sur le trunk | 3D | essai enregistré Paiement, étape 2 |  |
| 3.17 | Paiement · essai : R-EDGE traduit l'adresse | 3D | essai enregistré Paiement, étape 3 |  |
| 3.18 | Paiement · essai : résultat | 3D | essai enregistré Paiement, étape 4 |  |
| 3.19 | Vidéo · la caméra d'entrée | 3D | trajet prévu « Caméra », étape 1 : La caméra dans le bâtiment |  |
| 3.20 | Vidéo · le switch de sécurité | 3D | trajet prévu « Caméra », étape 2 : Le câble vers le switch de sécurité |  |
| 3.21 | Vidéo · trajet prévu vers le NVR | 3D | trajet prévu « Caméra », étape 3 : Les images vers l'enregistreur |  |
| 3.22 | Vidéo · la consultation | 3D | trajet prévu « Caméra », étape 4 : L'agent consulte les images |  |
| 3.23 | Vidéo · essai : l'image part | 3D | essai enregistré Vidéosurveillance, étape 1 |  |
| 3.24 | Vidéo · essai : routage par DSW-1 | 3D | essai enregistré Vidéosurveillance, étape 3 |  |
| 3.25 | Vidéo · essai : résultat | 3D | essai enregistré Vidéosurveillance, étape 5 |  |

## 4. Diagnostic IA en rejeu

| N° | Séquence | Vue | Ce qui est montré | Régie / observé |
|---|---|---|---|---|
| 4.1 | Le diagnostic | combinée | rejeu « Parcours complet », fenêtre 1, onglet Modèle |  |
| 4.2 | Une fenêtre sans alerte | combinée | rejeu « Parcours complet », fenêtre 1 |  |
| 4.3 | Une panne apparaît | combinée | rejeu « Parcours complet », fenêtre 2 |  |
| 4.4 | Première hypothèse et Top-3 | 3D | rejeu « Parcours complet », fenêtre 2 |  |
| 4.5 | Équipements concernés | 2D | rejeu « Parcours complet », fenêtre 2 |  |
| 4.6 | Causes indiscernables | combinée | rejeu « Paire indiscernable », fenêtre 2 |  |
| 4.7 | Diagnostic à l'aveugle | combinée | rejeu à l'aveugle, fenêtre 1 |  |
| 4.8 | La vérité terrain | combinée | rejeu à l'aveugle, fenêtre 1, vérité terrain révélée |  |
| 4.9 | Retour sans alerte | combinée | rejeu « Parcours complet », fenêtre 3 |  |

## 5. Diagnostic en direct

| N° | Séquence | Vue | Ce qui est montré | Régie / observé |
|---|---|---|---|---|
| 5.1 | Connexion à la VM | combinée | direct | observé : données à jour |
| 5.2 | L'état initial | combinée | direct | observé : données à jour |
| 5.3 | Injection de la panne | combinée | direct | **régie** : Injecter SW-SEC |
| 5.4 | La première alerte | combinée | direct | observé : première alerte après l'injection |
| 5.5 | Évolution du diagnostic | 3D | direct | observé : changement d'hypothèse principale |
| 5.6 | Localisation de la cause | combinée | direct | observé : cause injectée au rang 1 |
| 5.7 | Rétablissement | combinée | direct | **régie** : Rétablir |
| 5.8 | Les fenêtres suivantes | combinée | direct | observé : fenêtre sans alerte après le rétablissement |
| 5.9 | Bilan des délais mesurés | combinée | direct | observé : délais du cycle |
