# Phase 7.3 : script de la démonstration

Durée : environ 4 min. Il faut deux terminaux PowerShell à la racine du dépôt et un navigateur. Les commandes sont
celles qui ont servi à la répétition depuis un démarrage à froid
(voir [`SYNTHESE_7_3.md`](SYNTHESE_7_3.md)).

## Avant de commencer (une fois)

```powershell
$env:SMARTMALL_VM = "<utilisateur>@<adresse-vm>"
$env:SMARTMALL_VM_CLE = "<chemin de la clé SSH>"
```

## 1. Démarrage (terminal 1) : t = 0

```powershell
python scripts/live_server_7_2.py --deployer --demarrer --quiet
```

Ouvrir <http://127.0.0.1:8767/#vue=duo&direct=1>.
- **De 0 à 40 s environ :** copie des scripts, puis la VM monte la topologie. L'écran affiche « EN ATTENTE ».
- **Vers 40 à 55 s :** première fenêtre saine, bannière bleue « DIRECT · VM SmartMall · À JOUR ».

> À dire : « Chaque fenêtre de 16 s du collecteur de la VM est diagnostiquée dès sa fermeture par le modèle figé, et
> les deux vues se mettent à jour. »

## 2. La panne (terminal 2) : vers 1 min

```powershell
python scripts/live_server_7_2.py commande panne
```

- **Première alerte : 1 à 17 s après, selon le moment dans la fenêtre.** La fenêtre qui contient l'arrêt devient
  rouge.

  > À dire : « Le réseau ne va pas bien. »

  La cause en tête peut être fausse : cette fenêtre est à moitié saine, à moitié en panne.
- **Environ 16 s plus tard :** la première fenêtre entièrement en panne place **« Switch SW-SEC éteint » en tête**.
  SW-SEC est marqué « 1·3 » en 3D, au poste de sécurité, et en 2D. Le câble UP1-SW-SEC arrive 2ᵉ.

  > À dire : « Voici l'alerte, puis la localisation : deux délais différents. »

- Montrer les mesures indisponibles : SW-SEC, ses 3 interfaces, et les usages vidéo et parking du poste de sécurité.
- Touche `1` : bâtiment 3D seul ; touche `2` : réseau 2D seul ; touche `3` : côte à côte.

## 3. Retour à la normale (terminal 2) : vers 2 min

```powershell
python scripts/live_server_7_2.py commande retablir
```

- La fenêtre en cours peut encore alerter.
- La suivante est verte : « Pas d'alerte ».

## 4. Interruption du flux (terminal 2) : vers 3 min

```powershell
python scripts/live_server_7_2.py commande suspendre
```

- **4 s plus tard : « FLUX INTERROMPU ».** Bannière noire, vues grisées. Le dernier diagnostic reste affiché, marqué
  « dernier état connu, plus garanti ».

```powershell
python scripts/live_server_7_2.py commande reprendre
```

- **Les battements reviennent :** l'écran passe à « DONNÉES PÉRIMÉES », pas à « À JOUR ».
- **Nouvelle fenêtre valide :** « À JOUR ». La bande montre en pointillés la fenêtre perdue pendant l'interruption.

> À dire : « L'écran ne redevient vert que sur des données valides, jamais avec le temps. »

## 5. Fin

`Ctrl+C` dans le terminal 1, puis :

```powershell
python scripts/live_server_7_2.py commande arreter
```

La VM démonte sa topologie.

## Secours : la VM ne répond pas

La même commande du point 1 démarre quand même. Elle réessaie de joindre la VM toutes les 5 s, et lance le collecteur
dès que la VM répond.

En attendant, l'écran direct indique « FLUX INTERROMPU » et propose le bouton « Passer au rejeu (touche D) ». Le rejeu
de la 7.1 rejoue la même histoire sur des fenêtres enregistrées des essais, avec une bannière orange « REJEU » :
1. sain ;
2. SW-SEC éteint en tête ;
3. rétabli ;
4. puis la paire « caisse éteinte ou câble coupé ».

Utiliser `←` et `→` pour changer de fenêtre et `V` pour afficher la vérité terrain. Sans la VM et sans SSH :

```powershell
python scripts/replay_server_7_1.py
```

puis ouvrir <http://127.0.0.1:8767/#vue=duo&diag=parcours>.
