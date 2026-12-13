# Session en direct du 13/12/2026 (20:26 → arrêt), preuves conservées pour DT-06

Conservé avant l'arrêt, sans analyse. Heures en UTC (horloge de la VM). Aucune modification du pipeline.

## Actions opérateur de la session

- 19:57:48 debut
- 20:08:07 panne
- 20:08:36 retablir
- 20:09:13 suspendre
- 20:09:29 reprendre
- 20:09:48 arreter
- 20:10:05 fin
- 20:27:04 debut
- 20:29:20 panne
- 20:34:25 retablir

## Résumé des fenêtres diagnostiquées

- 289 fenêtres ; types : {'sain': 105, 'alerte': 184}
- Depuis 21:04 : 151 fenêtres ; cause en tête : {'F-NAT-R-EDGE-NAT_SRV-INFRA': 3, 'F-SVC-CAM-ENTREE-flux_vidéo': 112, 'F-ACL-DSW-1-ACL_81_vers_80': 36} ; 35 changements de cause en tête d'une fenêtre à la suivante.
- Alertes sans injection en cours : fenêtres 64 (20:44), 88 (20:50), 118 (20:58), 138 (21:03), puis état d'alerte continu avec alternance ACL DSW-1 81→80 / flux vidéo CAM-ENTREE.

Le serveur ne garde que la cause en tête de chaque fenêtre (`api/direct_mesures.json`) et les 40 dernières entrées d'historique. Les entrées complètes de chaque fenêtre (mesures brutes) sont dans `vm/sml_72_complet.tgz` (`sml_72/direct/flux.jsonl`, `sml_72/collecte/`), ce qui permet de recalculer le Top-3 avec le modèle figé en DT-06.

## Fichiers

- `api/session.json`, `api/direct_etat.json`, `api/direct_mesures.json` : état du serveur local (port 8767) juste avant l'arrêt.
- `local/` : `serveur.json`, `serveur.log`, `serveur.err.log` du lanceur.
- `vm/sml_72_complet.tgz` : dossier du collecteur `/tmp/sml_72` et `/tmp/sml_72.log` (flux, journal, sondages, battements, mesures par usage, vérité terrain, commandes).
- `vm/sml_72_apres_arret.tgz` : le même dossier après l'arrêt propre (`.\smartmall.ps1 -Arreter`, 21:46), avec les fenêtres 290 à 296 et la marque de fin du journal.
- `vm/etat_apres_arret.txt` : aucun processus du collecteur, 0 namespace, 0 bridge OVS, 0 veth.
- `vm/etat_avant_arret.txt`, `vm/etat_reseau_systeme.txt`, `vm/regles_compteurs_netns.txt` : processus, namespaces, OVS, routes, horloge, mémoire, dmesg et journal système, règles iptables et compteurs d'interfaces par namespace.

## Fenêtres (cause en tête)

| n | fin | type | cause en tête |
|---|---|---|---|
| 1 | 20:27:20 | sain |  |
| 2 | 20:27:36 | sain |  |
| 3 | 20:27:52 | sain |  |
| 4 | 20:28:08 | sain |  |
| 5 | 20:28:24 | sain |  |
| 6 | 20:28:40 | sain |  |
| 7 | 20:28:56 | sain |  |
| 8 | 20:29:12 | sain |  |
| 9 | 20:29:28 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 10 | 20:29:44 | alerte | F-OFF-SW-SEC |
| 11 | 20:30:00 | alerte | F-OFF-SW-SEC |
| 12 | 20:30:16 | alerte | F-OFF-SW-SEC |
| 13 | 20:30:32 | alerte | F-OFF-SW-SEC |
| 14 | 20:30:48 | alerte | F-OFF-SW-SEC |
| 15 | 20:31:04 | alerte | F-OFF-SW-SEC |
| 16 | 20:31:20 | alerte | F-OFF-SW-SEC |
| 17 | 20:31:36 | alerte | F-OFF-SW-SEC |
| 18 | 20:31:52 | alerte | F-OFF-SW-SEC |
| 19 | 20:32:08 | alerte | F-OFF-SW-SEC |
| 20 | 20:32:24 | alerte | F-OFF-SW-SEC |
| 21 | 20:32:40 | alerte | F-OFF-SW-SEC |
| 22 | 20:32:56 | alerte | F-OFF-SW-SEC |
| 23 | 20:33:12 | alerte | F-OFF-SW-SEC |
| 24 | 20:33:29 | alerte | F-OFF-SW-SEC |
| 25 | 20:33:45 | alerte | F-OFF-SW-SEC |
| 26 | 20:34:01 | alerte | F-OFF-SW-SEC |
| 27 | 20:34:17 | alerte | F-OFF-SW-SEC |
| 28 | 20:34:33 | alerte | F-ACL-DSW-1-ACL_81_vers_70 |
| 29 | 20:34:49 | sain |  |
| 30 | 20:35:05 | sain |  |
| 31 | 20:35:21 | sain |  |
| 32 | 20:35:37 | sain |  |
| 33 | 20:35:53 | sain |  |
| 34 | 20:36:09 | sain |  |
| 35 | 20:36:25 | sain |  |
| 36 | 20:36:41 | sain |  |
| 37 | 20:36:57 | sain |  |
| 38 | 20:37:13 | sain |  |
| 39 | 20:37:29 | sain |  |
| 40 | 20:37:45 | sain |  |
| 41 | 20:38:01 | sain |  |
| 42 | 20:38:17 | sain |  |
| 43 | 20:38:33 | sain |  |
| 44 | 20:38:49 | sain |  |
| 45 | 20:39:05 | sain |  |
| 46 | 20:39:21 | sain |  |
| 47 | 20:39:37 | sain |  |
| 48 | 20:39:53 | sain |  |
| 49 | 20:40:09 | sain |  |
| 50 | 20:40:25 | sain |  |
| 51 | 20:40:41 | sain |  |
| 52 | 20:40:57 | sain |  |
| 53 | 20:41:13 | sain |  |
| 54 | 20:41:29 | sain |  |
| 55 | 20:41:45 | sain |  |
| 56 | 20:42:01 | sain |  |
| 57 | 20:42:17 | sain |  |
| 58 | 20:42:33 | sain |  |
| 59 | 20:42:49 | sain |  |
| 60 | 20:43:05 | sain |  |
| 61 | 20:43:21 | sain |  |
| 62 | 20:43:37 | sain |  |
| 63 | 20:43:53 | sain |  |
| 64 | 20:44:09 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 65 | 20:44:25 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 66 | 20:44:41 | sain |  |
| 67 | 20:44:57 | sain |  |
| 68 | 20:45:13 | sain |  |
| 69 | 20:45:29 | sain |  |
| 70 | 20:45:45 | sain |  |
| 71 | 20:46:01 | sain |  |
| 72 | 20:46:17 | sain |  |
| 73 | 20:46:33 | sain |  |
| 74 | 20:46:49 | sain |  |
| 75 | 20:47:05 | sain |  |
| 76 | 20:47:21 | sain |  |
| 77 | 20:47:37 | sain |  |
| 78 | 20:47:53 | sain |  |
| 79 | 20:48:09 | sain |  |
| 80 | 20:48:25 | sain |  |
| 81 | 20:48:41 | sain |  |
| 82 | 20:48:57 | sain |  |
| 83 | 20:49:13 | sain |  |
| 84 | 20:49:29 | sain |  |
| 85 | 20:49:45 | sain |  |
| 86 | 20:50:01 | sain |  |
| 87 | 20:50:17 | sain |  |
| 88 | 20:50:33 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 89 | 20:50:49 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 90 | 20:51:05 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 91 | 20:51:21 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 92 | 20:51:37 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 93 | 20:51:53 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 94 | 20:52:09 | sain |  |
| 95 | 20:52:25 | sain |  |
| 96 | 20:52:41 | sain |  |
| 97 | 20:52:57 | sain |  |
| 98 | 20:53:13 | sain |  |
| 99 | 20:53:29 | sain |  |
| 100 | 20:53:45 | sain |  |
| 101 | 20:54:01 | sain |  |
| 102 | 20:54:17 | sain |  |
| 103 | 20:54:33 | sain |  |
| 104 | 20:54:49 | sain |  |
| 105 | 20:55:05 | sain |  |
| 106 | 20:55:21 | sain |  |
| 107 | 20:55:37 | sain |  |
| 108 | 20:55:53 | sain |  |
| 109 | 20:56:09 | sain |  |
| 110 | 20:56:25 | sain |  |
| 111 | 20:56:41 | sain |  |
| 112 | 20:56:57 | sain |  |
| 113 | 20:57:13 | sain |  |
| 114 | 20:57:29 | sain |  |
| 115 | 20:57:45 | sain |  |
| 116 | 20:58:01 | sain |  |
| 117 | 20:58:17 | sain |  |
| 118 | 20:58:33 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 119 | 20:58:49 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 120 | 20:59:05 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 121 | 20:59:21 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 122 | 20:59:37 | sain |  |
| 123 | 20:59:53 | sain |  |
| 124 | 21:00:09 | sain |  |
| 125 | 21:00:25 | sain |  |
| 126 | 21:00:41 | sain |  |
| 127 | 21:00:57 | sain |  |
| 128 | 21:01:13 | sain |  |
| 129 | 21:01:29 | sain |  |
| 130 | 21:01:45 | sain |  |
| 131 | 21:02:01 | sain |  |
| 132 | 21:02:17 | sain |  |
| 133 | 21:02:33 | sain |  |
| 134 | 21:02:49 | sain |  |
| 135 | 21:03:05 | sain |  |
| 136 | 21:03:21 | sain |  |
| 137 | 21:03:37 | sain |  |
| 138 | 21:03:53 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 139 | 21:04:09 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 140 | 21:04:25 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 141 | 21:04:41 | alerte | F-NAT-R-EDGE-NAT_SRV-INFRA |
| 142 | 21:04:57 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 143 | 21:05:13 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 144 | 21:05:29 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 145 | 21:05:45 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 146 | 21:06:01 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 147 | 21:06:17 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 148 | 21:06:33 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 149 | 21:06:49 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 150 | 21:07:05 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 151 | 21:07:21 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 152 | 21:07:37 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 153 | 21:07:53 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 154 | 21:08:09 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 155 | 21:08:25 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 156 | 21:08:41 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 157 | 21:08:57 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 158 | 21:09:13 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 159 | 21:09:29 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 160 | 21:09:45 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 161 | 21:10:01 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 162 | 21:10:17 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 163 | 21:10:33 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 164 | 21:10:49 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 165 | 21:11:05 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 166 | 21:11:21 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 167 | 21:11:37 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 168 | 21:11:53 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 169 | 21:12:09 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 170 | 21:12:25 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 171 | 21:12:41 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 172 | 21:12:57 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 173 | 21:13:13 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 174 | 21:13:29 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 175 | 21:13:45 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 176 | 21:14:01 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 177 | 21:14:17 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 178 | 21:14:33 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 179 | 21:14:49 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 180 | 21:15:05 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 181 | 21:15:21 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 182 | 21:15:37 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 183 | 21:15:53 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 184 | 21:16:09 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 185 | 21:16:25 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 186 | 21:16:41 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 187 | 21:16:57 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 188 | 21:17:13 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 189 | 21:17:29 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 190 | 21:17:45 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 191 | 21:18:01 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 192 | 21:18:17 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 193 | 21:18:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 194 | 21:18:50 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 195 | 21:19:06 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 196 | 21:19:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 197 | 21:19:38 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 198 | 21:19:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 199 | 21:20:10 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 200 | 21:20:26 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 201 | 21:20:42 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 202 | 21:20:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 203 | 21:21:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 204 | 21:21:30 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 205 | 21:21:46 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 206 | 21:22:02 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 207 | 21:22:18 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 208 | 21:22:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 209 | 21:22:50 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 210 | 21:23:06 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 211 | 21:23:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 212 | 21:23:38 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 213 | 21:23:54 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 214 | 21:24:10 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 215 | 21:24:26 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 216 | 21:24:42 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 217 | 21:24:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 218 | 21:25:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 219 | 21:25:30 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 220 | 21:25:46 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 221 | 21:26:02 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 222 | 21:26:18 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 223 | 21:26:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 224 | 21:26:50 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 225 | 21:27:06 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 226 | 21:27:22 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 227 | 21:27:38 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 228 | 21:27:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 229 | 21:28:10 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 230 | 21:28:26 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 231 | 21:28:42 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 232 | 21:28:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 233 | 21:29:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 234 | 21:29:30 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 235 | 21:29:46 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 236 | 21:30:02 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 237 | 21:30:18 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 238 | 21:30:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 239 | 21:30:50 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 240 | 21:31:06 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 241 | 21:31:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 242 | 21:31:38 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 243 | 21:31:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 244 | 21:32:10 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 245 | 21:32:26 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 246 | 21:32:42 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 247 | 21:32:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 248 | 21:33:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 249 | 21:33:30 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 250 | 21:33:46 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 251 | 21:34:02 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 252 | 21:34:18 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 253 | 21:34:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 254 | 21:34:50 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 255 | 21:35:06 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 256 | 21:35:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 257 | 21:35:38 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 258 | 21:35:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 259 | 21:36:10 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 260 | 21:36:26 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 261 | 21:36:42 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 262 | 21:36:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 263 | 21:37:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 264 | 21:37:30 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 265 | 21:37:46 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 266 | 21:38:02 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 267 | 21:38:18 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 268 | 21:38:34 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 269 | 21:38:50 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 270 | 21:39:06 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 271 | 21:39:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 272 | 21:39:38 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 273 | 21:39:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 274 | 21:40:10 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 275 | 21:40:26 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 276 | 21:40:42 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 277 | 21:40:58 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 278 | 21:41:14 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 279 | 21:41:30 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 280 | 21:41:46 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 281 | 21:42:02 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 282 | 21:42:18 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 283 | 21:42:34 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 284 | 21:42:50 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 285 | 21:43:06 | alerte | F-ACL-DSW-1-ACL_81_vers_80 |
| 286 | 21:43:22 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 287 | 21:43:38 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 288 | 21:43:54 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
| 289 | 21:44:10 | alerte | F-SVC-CAM-ENTREE-flux_vidéo |
