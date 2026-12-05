# Deuxième essai de fonctionnement sain : CAM-ENTREE enregistrée par le NVR, consultée depuis PC-SEC

**Statut :** réussi, deux essais sur deux, 5 décembre 2026. Ce document rend compte d'un essai, pas d'une
campagne. Il applique [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) §2 sur les chemins principaux de la
topologie v1 ([`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) §5.2), en fonctionnement normal, pour une seule
caméra.

## Verdict

Dans les deux essais, la caméra émulée a produit 8 images de test. Le NVR les a reçues et enregistrées,
toutes, sans trou ni altération. Depuis PC-SEC, l'agent a obtenu la dernière, l'image 8. Elle avait
le même contenu octet pour octet que l'image produite par la caméra et que le fichier enregistré par le
NVR. À la consultation, elle avait 1,1 s, sous le seuil de 5 s choisi pour l'essai. Les deux trajets
ont été observés aux cinq points de capture, à l'aller et au retour.

| | Essai 1 | Essai 2 |
|---|---|---|
| Production : images émises par CAM-ENTREE, numéros 1 à 8 sans trou | 8 / 8 | 8 / 8 |
| Enregistrement : images enregistrées par le NVR, même empreinte SHA-256 que la caméra et que le fichier sur disque | 8 / 8 | 8 / 8 |
| Accusé du NVR conforme pour chaque image (numéro et empreinte) | 8 / 8 | 8 / 8 |
| Consultation : image servie à PC-SEC | n° 8, la dernière enregistrée | n° 8 |
| Contenu consulté identique au produit et à l'enregistré | oui (`a0aec61e…`) | oui (`09ff666e…`) |
| Identité lue dans l'image elle-même (caméra, numéro, heure de production) | conforme | conforme |
| Âge de l'image à la consultation | 1,098 s | 1,098 s |
| Seuil de fraîcheur de l'essai | 5 s : respecté | respecté |
| Consultation journalisée par le NVR, source PC-SEC 10.20.81.10 | oui | oui |
| Passages observés, aller et retour | 8 sur 8 (4 par trajet) | 8 sur 8 |
| Environnement propre avant et après ; démon Open vSwitch inchangé | oui ; oui | oui ; oui |

Le second essai est reparti d'un environnement nettoyé et vérifié vide. Ses images sont différentes, car
leur heure de production y est inscrite.

## Ce qui a été construit

Sur la VM `SmartMall-Enterprise` (Ubuntu, Open vSwitch 3.7.1), le script
[`scripts/enterprise_camera_trial.py`](../../scripts/enterprise_camera_trial.py) construit les deux chemins
principaux. Il utilise quatre espaces de noms, des paires veth et trois ponts Open vSwitch. Tous les noms
commencent par `smc`, et le réseau de la VM n'est pas touché.

| Élément | Réalisation | Adresses et réglages | Provenance |
|---|---|---|---|
| CAM-ENTREE | espace de noms + programme caméra | 10.20.80.10/27, passerelle 10.20.80.1 | VLAN 80 /27 et passerelle .1 : [F] ; adresse : choix de l'essai, le `.pkt` ne donne pas d'adresse IP aux caméras |
| PC-SEC | espace de noms + programme de consultation | 10.20.81.10/27, passerelle 10.20.81.1 | [F] |
| SW-SEC | pont OVS | accès VLAN 80 (caméra) et 81 (PC-SEC) ; uplink en trunk 80, 81, VLAN natif 999 | [F] |
| DSW-1 | pont OVS (commutation) + espace de noms (routage) | SVI 80 : .2 et passerelle .1 ; SVI 81 : .2 et passerelle .1 | .2 et .1 : [F] ; .1 porté par DSW-1 actif : [D] |
| SW-SRV | pont OVS | uplink en trunk 80, VLAN natif 999 (liste minimale) ; accès VLAN 80 (NVR) | SW-SRV : [HC-02] |
| NVR | espace de noms + service d'enregistrement et de lecture | 10.20.80.20/27, port 8080 | NVR en VLAN 80 : [HC-04] ; adresse et port : choix de l'essai |

**Le déroulement :**
1. **Production.** CAM-ENTREE crée 8 images PNG, une toutes les 0,5 s. Chaque image affiche « CAM-ENTREE »,
   « IMAGE 00n » et son heure de production. Elle porte aussi ces trois valeurs dans ses métadonnées. La
   caméra garde une copie de chaque image et journalise son empreinte SHA-256.
2. **Enregistrement.** Chaque image est envoyée au NVR. Le NVR l'écrit sur disque, la journalise avec sa
   source, et répond avec le numéro et l'empreinte qu'il a calculés. La caméra vérifie cette réponse.
3. **Consultation.** Une seconde après la dernière image, PC-SEC demande au NVR la dernière image de
   CAM-ENTREE. PC-SEC vérifie que l'image vient de la bonne caméra, que son contenu est intact et que
   l'identité inscrite dans l'image correspond à celle annoncée par le NVR. Puis il mesure son âge.

**Simplification.** Les images passent par des requêtes HTTP, pas par un flux vidéo RTSP/RTP. L'essai
vérifie l'acheminement, l'enregistrement et la consultation, pas un codec ni un débit. Le débit par
caméra reste ouvert (T-08).

## Âge et seuil de fraîcheur

- **Mesure.** L'âge est la différence entre l'heure de réception sur PC-SEC et l'heure de production
  inscrite dans l'image. Les hôtes de l'émulateur partagent l'horloge de la VM, donc aucune
  synchronisation n'intervient.
- **Seuil de l'essai : 5 s.** Il est choisi pour cet essai seulement, et ne tranche pas O-02 ni Q-23.
  Il laisse une marge au délai fixe de 1 s entre la dernière image et la consultation, plus
  l'intervalle de 0,5 s entre deux images. Une image plus vieille que 5 s signalerait un
  enregistrement arrêté, pas une variation normale.
- **Valeurs observées.** 1,098 s dans les deux essais. Le délai de 1 s est voulu ; le reste couvre
  l'aller-retour de la demande dans la VM.
- **Délai d'enregistrement.** Entre la production d'une image et son enregistrement par le NVR, il est
  de 3 à 11 ms. C'est une valeur d'une VM au repos, sans autre trafic : elle n'est pas représentative
  d'un réseau réel, et aucune performance n'est revendiquée.

## Observé ou déduit

Des captures `tcpdump` sont prises en cinq points, tous sur des ports Open vSwitch. Chaque ouverture de
connexion porte le même numéro de séquence à tous les points de son trajet : 8 connexions pour les
images, et une pour la consultation. Ce sont donc bien les mêmes connexions qui traversent les trajets.

| Trajet | Passage | Point | Statut | Ce que montre la capture |
|---|---|---|---|---|
| Enregistrement | CAM-ENTREE → SW-SEC | P1 (`ssec-p1`) | **observé**, aller et retour | trames non étiquetées, 10.20.80.10 → 10.20.80.20:8080 |
| Enregistrement | SW-SEC → DSW-1 | P3 (`ssec-up1`) | **observé**, aller et retour | trames 802.1Q `vlan 80` |
| Enregistrement | DSW-1 → SW-SRV | P4 (`ssrv-up1`) | **observé**, aller et retour | trames `vlan 80`, adresse MAC source de la caméra, TTL 64 : **commuté, sans routage** |
| Enregistrement | SW-SRV → NVR | P5 (`ssrv-p1`) | **observé**, aller et retour | trames non étiquetées, MAC de la caméra, TTL 64 |
| Consultation | PC-SEC → SW-SEC | P2 (`ssec-p2`) | **observé**, aller et retour | trames non étiquetées, 10.20.81.10 → 10.20.80.20:8080 |
| Consultation | SW-SEC → DSW-1 | P3 (`ssec-up1`) | **observé**, aller et retour | trames `vlan 81`, TTL 64 |
| Consultation | DSW-1 → SW-SRV | P4 (`ssrv-up1`) | **observé**, aller et retour | trames `vlan 80`, adresse MAC source de la SVI 80 de DSW-1, TTL 63 : **routé 81 → 80 par DSW-1** |
| Consultation | SW-SRV → NVR | P5 (`ssrv-p1`) | **observé**, aller et retour | MAC de la SVI 80, TTL 63 ; au retour, TTL 63 en P3 et P2 (routé 80 → 81) |
| Contenu des images | caméra → NVR → PC-SEC | journaux et fichiers | **observé** | empreintes SHA-256 identiques pour chaque image : copie de la caméra, journal et fichier du NVR, image reçue par PC-SEC |
| Acheminement à l'intérieur de SW-SEC, DSW-1 et SW-SRV | | | **déduit** | arrivée sur le segment suivant ; aucune capture interne aux ponts |
| DSW-1 passerelle active (HSRP) | | | **déduit, non émulé** | .1 configuré directement sur DSW-1 ; pas de DSW-2 ni de HSRP |
| Liaisons de secours vers DSW-2, spanning tree | | | **hors périmètre** | non construites (chemins principaux seulement) |
| Filtrage inter-VLAN (matrice §7.1) | | | **non émulé** | PC-SEC → VLAN 80 est autorisé par la matrice [F] ; aucune ACL n'est en place |
| CAM-PARKING, CAM-GALERIE ; flux vidéo continu | | | **hors périmètre** | une seule caméra, une courte série d'images |

## Preuves

Elles sont dans
[`data/validation/enterprise_camera_trial/20261205T181326Z/`](../../data/validation/enterprise_camera_trial/20261205T181326Z/).

| Fichier (par essai, dans `trial1/` et `trial2/`) | Contenu |
|---|---|
| `camera_CAM-ENTREE.jsonl`, `camera_images/` | **production** : chaque image produite (numéro, heure, empreinte), son envoi et l'accusé du NVR ; copie des 8 images |
| `nvr_NVR.jsonl`, `nvr_stockage/CAM-ENTREE/`, `nvr_stockage_empreintes.json` | **enregistrement** : journal par image (source, numéro, empreinte, heures) et consultation servie ; les 8 fichiers enregistrés et leurs empreintes relues après l'essai |
| `poste_PC-SEC.jsonl`, `pc-sec_derniere_image.png` | **consultation** : demande, image reçue, identité lue dans l'image, âge, seuil et vérifications ; l'image affichée |
| `P1.pcap` à `P5.pcap`, avec leur lecture texte `P*_<interface>.txt` (`tcpdump -nn -e -v`) | captures aux cinq points, sur les deux trajets |
| `macs.json` | adresses MAC de la caméra, de PC-SEC, du NVR et des SVI 80 et 81 de DSW-1 |
| `commands.json`, `trial.json` | chaque commande et son code retour ; précontrôle, état propre avant et après, verdict, passages |

Au niveau de la série, on trouve `last_run.log` et `preflight.json`, puis les contrôles `clean_before_1`,
`down`, `clean_before_2` et `clean_after` (`.json` et `.rc`).

## Commandes

Sur la VM, depuis la copie du dépôt, la série complète prend environ 20 secondes :

```bash
sudo bash scripts/run_enterprise_camera_trials.sh 2>&1 | tee last_run.log
```

Pour relire le plan sans root : `python3 scripts/enterprise_camera_trial.py plan`.

## Tests

[`tests/test_enterprise_camera_trial.py`](../../tests/test_enterprise_camera_trial.py) compte 14 tests, sans
root, passés sous Windows et dans la VM.
- **Plan :**
  - adresses et provenance ;
  - liens et chemins du parcours « Caméra » de l'inventaire partagé ;
  - VLAN 80 et 81 en accès ; trunk 80 et 81 côté SW-SEC, et 80 seul côté SW-SRV ;
  - seul DSW-1 route, et aucun NAT ;
  - démontage complet, en commençant par les ponts.
- **Image :** l'identité est inscrite dans l'image et relue.
- **Analyse :**
  - essai réussi ;
  - cas refusés : image trop vieille, fichier enregistré différent, image qui n'est pas la dernière,
    consultation non routée ;
  - capture absente : le passage manquant est désigné.

## Suite

- Fait : l'essai 1 se rejoue dans les vues 2D et 3D, hors ligne, avec ses preuves, le PNG reçu, son âge et les empreintes recalculées ([`viewer/enterprise/README.md`](../../viewer/enterprise/README.md), « Rejouer l'essai caméra enregistré »).
- Étendre l'essai à CAM-PARKING et CAM-GALERIE, avec un journal par caméra : cela distingue une caméra
  muette d'une vidéo coupée.
- Remplacer la série d'images par un flux continu au débit qui sera fixé par T-08. Mesurer alors les
  pertes et l'âge en régime établi.
- Ajouter DSW-2, le trunk et HSRP (ou VRRP), puis vérifier que l'enregistrement et la consultation
  continuent sur le secours.
