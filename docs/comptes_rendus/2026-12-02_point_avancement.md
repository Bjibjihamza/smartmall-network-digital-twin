# SmartMall Network Digital Twin — Point d'avancement

**Date :** 2 décembre 2026
**Précédent point :** 25 novembre 2026 ([annexe](annexes/2026-11-25_point_avancement_chatgpt.md))
**Cadre méthodologique :** [guide de conception v2](annexes/2026-11_guide_conception_graph_ai_digital_twin_v2.pdf), phases P1 à P8

---

## 1. En une minute

- **Objectif :** détecter et **localiser** automatiquement une panne dans le réseau d'un centre commercial, en exploitant la structure du réseau (Graph AI), puis l'afficher dans un jumeau numérique.
- **Méthode :** on émule le réseau, on provoque des pannes connues, on mesure leurs effets. On obtient ainsi des données dont on connaît la cause exacte (vérité terrain).
- **Réalisé :** deux datasets validés.
  - **SMALL :** 7 équipements, 165 expériences.
  - **LARGE :** 35 équipements, 225 expériences.
- **Difficulté majeure :** l'horloge de l'environnement WSL2 faussait les mesures. Elle a été détectée, contournée par une machine virtuelle dédiée, et la protection mise en place a fonctionné en production.
- **Prochaine étape :** préparer les graphes, puis entraîner et comparer les modèles (règles, machine learning classique, GNN).

## 2. Où en est le plan (guide P1–P8)

| Phase | Contenu | État |
|---|---|---|
| **P1** Modélisation du réseau | Topologies SMALL, MEDIUM, LARGE | ✅ SMALL et LARGE opérationnelles ; MEDIUM définie, non émulée |
| **P2** Génération des données | Émulation, pannes, mesures, audit | ✅ Terminée (SMALL + LARGE) |
| **P3** Préparation des données | Tables, labels séparés, graphes par fenêtre, découpage | 🟡 En partie : tables et graphes prêts ; format d'entraînement à finaliser |
| **P4** Machine learning et GNN | Règles, Random Forest, GCN / GraphSAGE | ⏳ Prochaine étape |
| **P5** IA explicable (XAI) | Pourquoi le modèle désigne tel équipement | ⏳ À faire |
| **P6** Jumeau numérique | Affichage de l'état, des incidents, simulation « what-if » | ⏳ À faire |
| **P7** Intégration | Chaîne complète : mesure → graphe → diagnostic → affichage | ⏳ À faire |
| **P8** Évaluation | Comparaison chiffrée, généralisation, limites | ⏳ À faire |

## 3. Le réseau étudié

| Topologie | Équipements | Liens | Particularité |
|---|---|---|---|
| **SMALL** | 3 switches + 4 hôtes | 6 | Réseau en arbre, sans redondance : sert à mettre au point la méthode |
| **MEDIUM** | 6 switches + 8 hôtes | 17 | Définie, pas encore émulée |
| **LARGE** | 11 switches + 24 hôtes | 43 | Réseau redondant (boucles) : un protocole (RSTP) garde 9 liens en secours |

**Structure de LARGE :**

```
Distribution (3)  DSW-1 (switch central) · DSW-2 · DSW-3          reliés entre eux et aux switches d'accès
Accès (8)         Administration · Boutiques A · Boutiques B · Paiement · Sécurité · IoT · Wi-Fi · Services
Équipements (24)  PC administratifs, imprimante, PC de boutiques, caisses (POS), terminal de paiement,
                  caméras + enregistreur vidéo, capteurs + climatisation, clients Wi-Fi invités et personnel,
                  serveurs DNS, Web et supervision
```

## 4. Outils et bibliothèques

| Usage | Outils |
|---|---|
| Émulation du réseau | **Mininet** (réseau virtuel), **Open vSwitch** (switches, protocole RSTP) |
| Trafic et pannes | **iperf3** (trafic), **ping** (connectivité, temps de réponse), **tc / netem** (délai, pertes, limitation de débit) |
| Environnement Linux | Ubuntu 22.04 sous **WSL2** (au départ), puis Ubuntu 26.04 sous **VMware** (production LARGE) |
| Horloge | **chrony** : synchronisation de l'heure de la machine virtuelle |
| Code | **Python**. Le cœur n'utilise que la bibliothèque standard, ce qui le rend facile à reproduire. **networkx** et **matplotlib** pour les vérifications et figures des topologies |
| IA (prévu) | **pandas**, **scikit-learn** (référence Random Forest), **PyTorch** et **PyTorch Geometric** (GNN), **SHAP** et **GNNExplainer** (explications) |
| Suivi | Git / GitHub, Conda sous Windows |

## 5. Ce qui a été fait

| Date | Étape | Résultat |
|---|---|---|
| 25 nov. | **SMALL complet** : environnement, scénarios de panne, audit automatique, dataset | 165 expériences validées |
| 28 nov. | **LARGE, phases 1 à 3** : moteur rendu indépendant de la topologie, émulation du réseau redondant, essai pilote de 24 expériences | Chaque type de panne et sa visibilité vérifiés sur LARGE |
| 28 nov. | **Conception de la campagne LARGE** : 45 conditions × 5 répétitions = 225 expériences, en 5 tranches de 45 | Plan validé à blanc |
| 29 nov. | **Pré-test** de 16 expériences | 16/16 réussies |
| 29–30 nov. | **Lancement sur WSL2 → problème d'horloge** (voir §6) | 2 tentatives arrêtées et exclues |
| 1er déc. | **Machine virtuelle VMware dédiée** : installation, qualification en 8 étapes (V0–V7), 2 défauts corrigés (voir §7) | Environnement validé |
| 1er–2 déc. | **Production LARGE** : 5 tranches | **225/225 expériences acceptées** |
| 2 déc. | Rapatriement sous Windows, vérification, nettoyage et publication du dépôt | 4 080 fichiers de preuves vérifiés ; dépôt à jour sur GitHub |

**Temps de production LARGE :**

- Une expérience dure environ **2 minutes** (construction du réseau, 3 phases normal / panne / rétablissement, nettoyage).
- Une tranche de 45 expériences dure environ **1 h 35 de mesures**, et environ **1 h 45** avec les contrôles d'horloge et l'archivage.
- Au total, 272 exécutions (dont les reprises) représentent **environ 9 h 45 de mesures**, réparties du 1er décembre au soir au 2 décembre après-midi.

## 6. Le problème d'horloge et sa solution

**Pourquoi l'horloge compte.** Chaque mesure couvre une fenêtre de 4 secondes. Si l'horloge saute ou dérive, les débits, les délais et les pertes calculés sont faux, et les retards ou limitations simulés eux-mêmes ne durent plus ce qu'ils devraient.

**Problème rencontré (WSL2, 29–30 nov.) :**

- L'horloge Linux de WSL2 était tirée par deux références en désaccord d'environ 0,5 s : l'heure de Windows et l'heure Internet (NTP).
- Elle sautait de 0,02 à 0,7 s et accélérait ou ralentissait jusqu'à ±8 %.
- Conséquence : des fenêtres de 3,4 s au lieu de 4 s, et un trafic mesuré à 6,4 Mb/s pour 5 Mb/s envoyés.
- Un redémarrage de WSL, un redémarrage de Windows et une resynchronisation n'ont pas suffi. Un correctif logiciel était impossible, car ce sont les mécanismes du noyau eux-mêmes qui tournent à la mauvaise vitesse.

**Solution en deux volets :**

1. **Détecter.** Chaque expérience enregistre désormais l'état de l'horloge. L'audit rejette automatiquement toute fenêtre affectée, et un test d'horloge de 5 minutes doit réussir avant chaque tranche.
2. **Changer d'environnement.** La production a été déplacée sur une machine virtuelle Ubuntu dédiée (VMware), dont l'heure est réglée par un seul mécanisme (chrony).

**Preuve que la protection fonctionne :**

- Pendant la tranche 5, la machine virtuelle a été mise en pause (veille de l'ordinateur hôte).
- À la reprise, son horloge rattrapait son retard à +8,33 %.
- L'audit a rejeté automatiquement les 44 expériences concernées, qui ont été rejouées. Aucune donnée faussée n'est entrée dans le dataset.

## 7. Autres difficultés résolues

| Problème | Cause | Solution |
|---|---|---|
| Plantages d'Open vSwitch à l'arrêt du réseau (VMware) | Défaut d'OVS quand les liens sont supprimés avant les switches en mode RSTP | Suppression des switches en une seule opération avant les liens, puis contrôle systématique après chaque expérience : 0 plantage ensuite |
| Collecte des mesures trop lente (VMware) | 124 commandes lancées l'une après l'autre à chaque mesure | Une seule commande groupée : **0,71 s → 0,14 s** par mesure |
| Version différente d'iperf3 sur VMware | Comportement légèrement différent dans un cas particulier | Écart analysé, puis accepté par décision documentée, sans changer les seuils de qualité |
| Pannes au comportement identique | Certaines pannes donnent exactement les mêmes symptômes | Ces cas sont identifiés et documentés, et l'évaluation devra en tenir compte |

**Piste étudiée et mise en pause :** l'exécution sur un serveur VPS partagé avec des services de production. Un conteneur isolé et une surveillance ont été préparés, mais pas déployés : la production VMware a abouti avant.

## 8. Résultats obtenus

| | SMALL | LARGE |
|---|---|---|
| Expériences acceptées | 165 | 225 (sur 272 exécutions) |
| Fenêtres de mesure (instantanés de graphe) | 1 431 | 2 025 |
| Types de panne | coupure de lien, panne de switch/hôte, switch « muet », délai, pertes, limitation de débit, réseau sain | les mêmes |
| Contrôles qualité du dataset | 19/19 | 19/19 |
| Résultat conforme à la prédiction | — | 224/225 |

- **Fiabilité :** les 47 exécutions rejetées sont toutes conservées avec leur motif. Rien n'a été supprimé ni retouché.
- **Reproductibilité :** reconstruit sous Windows à partir des preuves, le dataset LARGE est identique au dataset d'origine.
- **Logiciel :** 237 tests automatiques réussis.
- **Constat scientifique clé :** d'après l'analyse de conception, environ **un tiers des incidents LARGE (80/225)** ne sont pas visibles par de simples tests de connectivité (ping). Il faut combiner plusieurs mesures et la structure du réseau, ce qui justifie l'approche Graph AI.

## 9. Prochaines étapes

| Ordre | Étape | Livrable |
|---|---|---|
| 1 | **Finir P3** : choix des mesures données au modèle, format graphe pour l'entraînement, découpage entraînement / test par expérience | Données prêtes pour l'apprentissage, sans fuite d'information |
| 2 | **Méthodes de référence** : règles de connectivité, Random Forest | Premiers scores de localisation |
| 3 | **GNN** (GCN, GraphSAGE) sur SMALL puis LARGE, et test « entraîné sur SMALL, testé sur LARGE » | Comparaison GNN / méthodes classiques |
| 4 | **Explications (XAI)** sur des cas réussis, des erreurs et des cas ambigus | Diagnostic justifié |
| 5 | **Jumeau numérique** : relecture des incidents sur la topologie, puis simulation « what-if » | Interface de démonstration |
| 6 | **Intégration et évaluation finale** | Chaîne complète et rapport de résultats |

**Décisions à prendre :**

- Le modèle doit-il désigner un équipement, un lien, ou les deux ?
- Faut-il lancer une campagne MEDIUM, ou SMALL et LARGE suffisent-ils pour l'évaluation ?

## 10. Points d'attention

- **Simulation ≠ matériel réel :** Mininet ne reproduit pas toutes les pannes matérielles ni toutes les fonctions Cisco.
- **Limite de l'IA :** si deux pannes produisent exactement les mêmes mesures, aucun modèle ne peut les distinguer. Ces cas seront signalés, pas cachés.
- **Résultats sur SMALL :** sur un petit réseau sans redondance, des règles simples peuvent égaler le GNN. Le véritable test est LARGE.
- **Garder la machine VMware :** c'est le seul environnement validé pour produire de nouvelles expériences.
