# SmartMall — guide de démonstration

Pour le présentateur. Il n'est pas affiché dans l'interface.

## Avant la séance

1. Démarrer la VM, puis lancer `.\smartmall.ps1 -Regie`. Attendre « serveur prêt ». La première fenêtre arrive en 40 à 55 s.
2. Si la VM ne répond pas, le lanceur passe en rejeu seul et le dit. La démonstration reste possible jusqu'à l'étape 4 incluse.
3. Appuyer sur `P` pour entrer en mode présentation, puis sur `F` pour le plein écran.

## Commandes

| Touche | Effet |
|---|---|
| `P` | Entrer en mode présentation ou en sortir (l'écran reste tel quel) |
| `Page suiv.` / `Page préc.` | Étape suivante ou précédente (les télécommandes de présentation envoient ces touches) |
| `Alt+1` … `Alt+5` | Aller directement à une étape |
| `F` | Plein écran (en mode présentation) |
| `1` `2` `3` | Vue 3D, 2D ou combinée, à toute étape |
| `←` `→`, `Espace` | Rejeu : fenêtre précédente ou suivante, lecture automatique |
| `Échap` | Désélectionner, puis recentrer (ne quitte pas la présentation) |

Changer d'étape ne déclenche jamais d'action sur la VM. Injecter, rétablir, suspendre et arrêter se font uniquement par un clic dans la régie.

## Parcours

**1 · Jumeau numérique.** Bâtiment 3D en vue générale. Cliquer un équipement pour ouvrir sa fiche ; « Aller à » pour cadrer une zone.

**2 · Infrastructure réseau.** Topologie 2D avec la légende. Les équipements en pointillés relèvent de la conception seulement : ils ne sont pas émulés. `3` affiche la vue combinée.

**3 · Services métier.** Choisir un seul usage : Paiement, Vidéosurveillance ou Parking. Le sélecteur distingue le trajet prévu, l'essai enregistré (daté) et la simulation illustrative.

**4 · Diagnostic IA en rejeu.**
- **Scénario annoncé** : choisir le scénario dans la liste, puis `→` fenêtre par fenêtre ou `Espace` pour la lecture automatique.
- **Diagnostic à l'aveugle** : cocher la case ; les enregistrements deviennent A à D. « Révéler la situation » ouvre la vérité terrain, et seulement à ce moment-là.
- **Paire indiscernable** : l'enregistrement « Caisse éteinte ou câble coupé » (A en mode aveugle).
- Les hypothèses et leur ordre sont ceux du modèle, sans aucune retouche.

**5 · Diagnostic en direct.** La régie s'ouvre à gauche.

1. Vérifier que la puce indique « Direct · Données à jour ».
2. Attendre une fenêtre sans alerte.
3. Régie : **Injecter SW-SEC**.
4. Observer la première alerte. Son hypothèse principale peut être fausse (constaté en DT-04 : NAT sur R-EDGE) ; c'est un résultat réel.
5. SW-SEC passe en tête à la fenêtre suivante en général. Lire les délais du cycle sous les hypothèses.
6. Régie : **Rétablir**. Une alerte transitoire peut encore apparaître avant la fenêtre saine.
7. **Arrêter** (avec confirmation) à la fin, ou laisser tourner.

Les délais partent de la fin de l'application de la commande sur la VM et s'arrêtent à la réception de la fenêtre. L'intervalle affiché couvre la durée d'application. Le détail est dans l'infobulle de chaque délai.

## Si le direct pose problème

| Situation | À l'écran | Que faire |
|---|---|---|
| VM indisponible, échec SSH | « VM indisponible », nouvel essai toutes les 5 s | « Ouvrir le rejeu » ou `Alt+4` |
| Première fenêtre lente | « Attente de la première fenêtre » et le temps écoulé | Montrer le rejeu, puis revenir avec `Alt+5` |
| Flux interrompu | « Flux interrompu » ; le dernier résultat est grisé et marqué historique | Régie : Reprendre, ou passer au rejeu |
| Serveur arrêté | « Serveur injoignable » | Relancer `.\smartmall.ps1` ; le rejeu a besoin du serveur |

Une fenêtre enregistrée n'est jamais présentée comme du direct : la puce indique toujours « Rejeu » ou « Direct ».

## Après la séance

Lancer `.\smartmall.ps1 -Arreter`. Il vérifie que le collecteur s'est arrêté et qu'aucun namespace ni bridge ne reste sur la VM.
