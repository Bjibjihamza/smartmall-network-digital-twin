/* SmartMall DT-05.2: the presentation script. Declarative: chapters, then the sequences of each chapter, in order.
 * The viewer (app.js) applies a sequence with the functions that already exist (views, selection, guided routes,
 * recorded trials, diagnostic replay, live diagnostic). Nothing here computes or changes a diagnosis.
 *
 * Fields of a sequence (all optional except id, chapter, title, note):
 *   view     "3d" | "2d" | "duo"
 *   frame    { zone: <id of SMInventory.VIEWS> } for the 3D view, and/or { ids: [...] } for the 2D view
 *   sel      the equipment whose card is opened
 *   panel    "infra" | "services" | null (the diagnostic and usage panels open by themselves)
 *   cables   show every connection; legend: show the legend
 *   route    { id, step }   a step of a guided route (SMInventory.PARCOURS): planned path
 *   trial    { mode, step } a reading step of a recorded trial ("park", "rec" = payment, "cam"): replayed evidence
 *   replay   { sc, fen, blind, tech } a recorded window (scenario id, window from 1), blind mode, technical tab
 *   live     true: the live diagnostic of the VM
 *   action   a control-room action the presenter is expected to click; never sent by the presentation
 *   observe  what the live sequence waits for, read from the real timeline: "a_jour", "alerte", "hypothese",
 *            "localisation", "sain", "delais"
 *   note     what the presenter can say (never shown on the projected screen unless asked)
 */
(function (root, factory) {
  const m = factory();
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMPresentationScript = m;
})(this, function () {
  "use strict";

  const CHAPTERS = [
    { id: "jumeau", name: "Découverte du Digital Twin", short: "Jumeau" },
    { id: "reseau", name: "Infrastructure réseau", short: "Réseau" },
    { id: "services", name: "Services métier", short: "Services" },
    { id: "rejeu", name: "Diagnostic IA en rejeu", short: "Rejeu" },
    { id: "direct", name: "Diagnostic en direct", short: "Direct" },
  ];

  const SEQUENCES = [
    // ------------------------------------------------------------------ 1. Découverte du Digital Twin
    { id: "vue-generale", chapter: "jumeau", title: "Le centre commercial", view: "3d", frame: { zone: "all" },
      note: "Le jumeau numérique d'un centre commercial : le bâtiment en 3D et, à côté, son réseau d'entreprise en 2D. Une seule application, un seul état partagé entre les deux vues." },
    { id: "zones", chapter: "jumeau", title: "Les zones fonctionnelles", view: "3d", frame: { zone: "all" }, panel: "infra",
      note: "Le réseau suit l'organisation du bâtiment : administration, galeries, exploitation, salle serveurs, Wi-Fi, sécurité, parking et IoT. La topologie de conception compte 36 équipements et 44 liens." },
    { id: "equipement", chapter: "jumeau", title: "Un équipement et sa fiche", view: "3d", sel: "SW-SEC",
      note: "Chaque équipement a sa fiche : rôle, zone, VLAN, connexions, et s'il est émulé dans la VM. SW-SEC, le switch de sécurité, sera la panne de la démonstration en direct." },
    { id: "physique-reseau", chapter: "jumeau", title: "Emplacement et connexions", view: "duo", sel: "SW-SEC",
      note: "Vue combinée : à gauche où se trouve l'équipement, à droite à quoi il est relié. Une sélection d'un côté se répercute de l'autre." },

    // ------------------------------------------------------------------ 2. Infrastructure réseau
    { id: "topologie", chapter: "reseau", title: "La topologie générale", view: "2d", frame: { ids: [] },
      note: "La topologie v1 en couches : Internet simulé, bordure, cœur de distribution, accès, puis les équipements. Chaque switch d'accès correspond à une zone du bâtiment." },
    { id: "hierarchie", chapter: "reseau", title: "Organisation hiérarchique", view: "2d", sel: "DSW-1",
      note: "DSW-1 est le cœur : il route entre les VLAN et dessert tous les switchs d'accès. Tout le trafic inter-zones passe par lui, ce qui en fait un point clé du diagnostic." },
    { id: "bordure", chapter: "reseau", title: "Bordure, distribution et accès", view: "2d", sel: "R-EDGE",
      frame: { ids: ["SRV-EXTERNAL", "R-ISP", "R-EDGE", "DSW-1", "DSW-2", "SW-COM-N", "SW-SEC"] },
      note: "En haut, R-EDGE fait la traduction d'adresses (NAT) vers le fournisseur R-ISP et le service externe simulé. En dessous, la distribution DSW-1 et DSW-2, puis les switchs d'accès." },
    { id: "secours", chapter: "reseau", title: "Liens principaux et de secours", view: "2d", sel: "DSW-2", cables: true,
      note: "Chaque switch d'accès a deux uplinks : vers DSW-1, chemin principal, et vers DSW-2, secours prévu par la conception. DSW-2 et ces liens de secours ne sont pas émulés dans la VM." },
    { id: "perimetre", chapter: "reseau", title: "Conception et périmètre émulé", view: "2d", legend: true, sel: "PC-ADM1",
      note: "Trait plein : émulé dans la VM, 19 équipements et 3 objets IoT. Pointillés : conception seulement, aucune mesure n'en provient. Les 77 causes candidates du modèle figé visent 34 éléments, tous émulés ; ce que la conception montre au-delà n'est ni mesuré ni classé." },
    { id: "correspondance", chapter: "reseau", title: "Du schéma au bâtiment", view: "duo", sel: "SW-COM-N",
      note: "La même sélection dans les deux vues : SW-COM-N est un switch du schéma, et un local technique de la galerie nord dans le bâtiment." },

    // ------------------------------------------------------------------ 3. Services métier: parking
    { id: "parking-zone", chapter: "services", title: "Parking · la zone", view: "3d", frame: { zone: "parking" },
      note: "Premier usage : l'accès au parking. Avant toute panne, quatre usages ont été validés dans la VM (paiement, vidéosurveillance, parking, Wi-Fi) ; trois sont rejoués ici." },
    { id: "parking-badge", chapter: "services", title: "Parking · le lecteur de badge", view: "3d", route: { id: "parking", step: 0 }, sel: "BADGE-PARKING",
      note: "Le lecteur de badge à l'entrée, à hauteur du conducteur." },
    { id: "parking-barriere", chapter: "services", title: "Parking · barrière et capteur", view: "3d", route: { id: "parking", step: 0 }, sel: "DOOR-PARKING",
      note: "La barrière et son capteur de position, qui dit si elle est ouverte ou fermée." },
    { id: "parking-local", chapter: "services", title: "Parking · fonctionnement local", view: "3d", route: { id: "parking", step: 1 },
      note: "Les trois objets dépendent en local de la passerelle IOT-GW, sans câble réseau : un badge autorisé ouvre la barrière même si le réseau est coupé." },
    { id: "parking-passerelle", chapter: "services", title: "Parking · la passerelle IoT", view: "duo", sel: "IOT-GW",
      note: "IOT-GW est le seul élément du parking sur le réseau : il est relié à SW-IOT, dans la zone bâtiment / IoT." },
    { id: "parking-trajet", chapter: "services", title: "Parking · commande distante prévue", view: "3d", route: { id: "parking", step: 2 },
      note: "Trajet prévu de la commande : PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW. C'est la conception, pas encore une mesure." },
    { id: "parking-retour", chapter: "services", title: "Parking · retour de position prévu", view: "3d", route: { id: "parking", step: 3 },
      note: "Le capteur renvoie la position de la barrière à PC-SEC par le même chemin principal." },
    { id: "parking-essai-coupure", chapter: "services", title: "Parking · essai : réseau coupé", view: "3d", trial: { mode: "park", step: 0 },
      note: "Essai enregistré dans la VM. Réseau coupé : PC-SEC ne joint plus IOT-GW. C'est voulu, pour vérifier le fonctionnement local." },
    { id: "parking-essai-badge", chapter: "services", title: "Parking · essai : ouverture locale", view: "3d", trial: { mode: "park", step: 1 },
      note: "Toujours réseau coupé : un badge autorisé ouvre la barrière en local. Les preuves de chaque étape sont consultables." },
    { id: "parking-essai-distant", chapter: "services", title: "Parking · essai : commande distante", view: "3d", trial: { mode: "park", step: 3 },
      note: "Réseau rétabli : PC-SEC envoie la commande, IOT-GW répond « Commande reçue »." },
    { id: "parking-essai-resultat", chapter: "services", title: "Parking · essai : résultat", view: "3d", trial: { mode: "park", step: 4 },
      note: "Résultat : ouverture confirmée par le capteur, et non par la seule commande. Usage validé deux fois depuis un état propre." },

    // ------------------------------------------------------------------ 3. Services métier: payment
    { id: "paiement-caisse", chapter: "services", title: "Paiement · la caisse POS-A", view: "3d", route: { id: "caisse", step: 0 },
      note: "Deuxième usage : le paiement par carte. La caisse POS-A, boutique A, galerie nord." },
    { id: "paiement-connexion", chapter: "services", title: "Paiement · la connexion au réseau", view: "3d", route: { id: "caisse", step: 1 },
      note: "Un câble d'accès relie POS-A au switch de la galerie nord, SW-COM-N." },
    { id: "paiement-uplinks", chapter: "services", title: "Paiement · vers la distribution", view: "3d", route: { id: "caisse", step: 2 },
      note: "SW-COM-N remonte à DSW-1, chemin principal, et à DSW-2, secours prévu par la conception." },
    { id: "paiement-trajet", chapter: "services", title: "Paiement · trajet prévu", view: "3d", route: { id: "caisse", step: 3 },
      note: "Trajet prévu : POS-A → SW-COM-N → DSW-1 → R-EDGE (NAT) → R-ISP → service de paiement simulé." },
    { id: "paiement-essai-vlan", chapter: "services", title: "Paiement · essai : le VLAN sur le trunk", view: "3d", trial: { mode: "rec", step: 1 },
      note: "Essai enregistré : sur l'uplink SW-COM-N → DSW-1, la capture montre la même connexion étiquetée VLAN 31, le VLAN de la caisse." },
    { id: "paiement-essai-nat", chapter: "services", title: "Paiement · essai : R-EDGE traduit l'adresse", view: "3d", trial: { mode: "rec", step: 2 },
      note: "Avant R-EDGE, la source est 10.20.31.10 ; après, 198.51.100.2, même port et même séquence. Le compteur de la règle NAT passe de 0 à 1." },
    { id: "paiement-essai-resultat", chapter: "services", title: "Paiement · essai : résultat", view: "3d", trial: { mode: "rec", step: 3 },
      note: "Le service accepte, la caisse reçoit la confirmation. Résultat lu dans les traces de l'essai, pas simulé." },

    // ------------------------------------------------------------------ 3. Services métier: video surveillance
    { id: "camera", chapter: "services", title: "Vidéo · la caméra d'entrée", view: "3d", route: { id: "camera", step: 0 },
      note: "Troisième usage : la vidéosurveillance. CAM-ENTREE filme le hall d'entrée." },
    { id: "camera-switch", chapter: "services", title: "Vidéo · le switch de sécurité", view: "3d", route: { id: "camera", step: 1 },
      note: "Son câble rejoint SW-SEC, au poste de sécurité. C'est le switch que nous couperons en direct." },
    { id: "camera-trajet", chapter: "services", title: "Vidéo · trajet prévu vers le NVR", view: "3d", route: { id: "camera", step: 2 },
      note: "Trajet prévu des images : SW-SEC → DSW-1 → SW-SRV → NVR, l'enregistreur en salle serveurs." },
    { id: "camera-composants", chapter: "services", title: "Vidéo · la consultation", view: "3d", route: { id: "camera", step: 3 },
      note: "L'agent consulte les images depuis PC-SEC, par le même cœur de réseau." },
    { id: "camera-essai-envoi", chapter: "services", title: "Vidéo · essai : l'image part", view: "3d", trial: { mode: "cam", step: 0 },
      note: "Essai enregistré : la caméra envoie l'image n° 008 au NVR." },
    { id: "camera-essai-routage", chapter: "services", title: "Vidéo · essai : routage par DSW-1", view: "3d", trial: { mode: "cam", step: 2 },
      note: "PC-SEC demande l'image : la requête passe du VLAN 81 au VLAN 80 par DSW-1, TTL décrémenté à 63. Le routage inter-VLAN est observé, pas supposé." },
    { id: "camera-essai-resultat", chapter: "services", title: "Vidéo · essai : résultat", view: "3d", trial: { mode: "cam", step: 4 },
      note: "PC-SEC reçoit l'image : même empreinte sur la caméra, le NVR et le poste, et elle est récente. Usage validé." },

    // ------------------------------------------------------------------ 4. Diagnostic IA en rejeu
    { id: "modele", chapter: "rejeu", title: "Le diagnostic", view: "duo", replay: { sc: "parcours", fen: 1, tech: "modele" },
      note: "Une fenêtre de 16 s de mesures du collecteur entre, un diagnostic sort : détection par régression logistique, puis classement des causes par forêt aléatoire. Campagne de 522 essais ; modèle entraîné sur la partie d'entraînement, figé avant la lecture des tests A et B." },
    { id: "sans-alerte", chapter: "rejeu", title: "Une fenêtre sans alerte", view: "duo", replay: { sc: "parcours", fen: 1 },
      note: "Fenêtre enregistrée avant la panne. Pas d'alerte, sur les mesures disponibles. Rien n'est déclaré sain : seuls les équipements mesurés sont jugés." },
    { id: "panne", chapter: "rejeu", title: "Une panne apparaît", view: "duo", replay: { sc: "parcours", fen: 2 },
      note: "Fenêtre suivante du même essai : le détecteur dépasse son seuil. Sur les tests figés : 138 pannes sur 138 détectées au test A, 3 fausses alertes sur 325 fenêtres saines." },
    { id: "top3", chapter: "rejeu", title: "Première hypothèse et Top-3", view: "3d", replay: { sc: "parcours", fen: 2 },
      note: "Le modèle classe les causes : SW-SEC éteint en premier. Top-1 de 78 % au test A et 79 % au test B, et la vraie cause est dans le Top-3 pour toutes les fenêtres en panne des tests A et B." },
    { id: "equipements", chapter: "rejeu", title: "Équipements concernés", view: "2d", replay: { sc: "parcours", fen: 2 },
      note: "Les mêmes marques dans le réseau : le rang est porté sur l'équipement ou le lien. Le surlignage vient uniquement de la sortie du modèle." },
    { id: "paire", chapter: "rejeu", title: "Causes indiscernables", view: "duo", replay: { sc: "paire", fen: 2 },
      note: "Caisse éteinte ou câble coupé : les mesures ne les séparent pas. Le modèle le dit au lieu de trancher au hasard. 14 paires de ce type ont été identifiées." },
    { id: "aveugle", chapter: "rejeu", title: "Diagnostic à l'aveugle", view: "duo", replay: { sc: "cible_reservee", fen: 1, blind: true },
      note: "Un enregistrement dont la situation est cachée. Le jury lit le diagnostic comme un exploitant, sans connaître la panne." },
    { id: "verite", chapter: "rejeu", title: "La vérité terrain", view: "duo", replay: { sc: "cible_reservee", fen: 1, blind: true, tech: "verite" },
      note: "Révélation : une fenêtre du test B, sur une cible jamais vue à l'entraînement. La panne injectée n'est pas classée première : c'est une limite réelle du modèle, montrée telle quelle." },
    { id: "retour", chapter: "rejeu", title: "Retour sans alerte", view: "duo", replay: { sc: "parcours", fen: 3 },
      note: "Dans cet enregistrement, la fenêtre qui suit le rétablissement ne donne plus d'alerte : aucune panne détectée sur les mesures disponibles, ce qui ne démontre pas à lui seul le bon état de chaque équipement." },

    // ------------------------------------------------------------------ 5. Diagnostic en direct
    { id: "connexion", chapter: "direct", title: "Connexion à la VM", view: "duo", live: true, observe: "a_jour",
      note: "Le collecteur tourne dans la VM sur le réseau émulé. Chaque fenêtre de 16 s est diagnostiquée à son arrivée, par le même modèle que le rejeu." },
    { id: "etat-initial", chapter: "direct", title: "L'état initial", view: "duo", live: true, observe: "a_jour",
      note: "On attend une fenêtre sans alerte. La régie agit sur la VM ; le modèle n'en reçoit rien, il ne voit que les mesures." },
    { id: "injection", chapter: "direct", title: "Injection de la panne", view: "duo", live: true, action: "panne",
      note: "J'éteins SW-SEC depuis la régie. La présentation ne le fait jamais à ma place : c'est ce clic, et lui seul." },
    { id: "premiere-alerte", chapter: "direct", title: "La première alerte", view: "duo", live: true, observe: "alerte",
      note: "L'alerte arrive à la fin de la fenêtre en cours. Sa première hypothèse peut être fausse : en DT-04, la fenêtre de première alerte plaçait le NAT de R-EDGE en tête. Explication possible, non démontrée : la panne ne couvrait qu'une partie de cette fenêtre." },
    { id: "evolution", chapter: "direct", title: "Évolution du diagnostic", view: "3d", live: true, observe: "hypothese",
      note: "La fenêtre suivante peut couvrir entièrement la panne, et l'hypothèse principale peut alors changer, sans garantie. Rien n'est filtré ni retardé : chaque fenêtre est montrée telle que le modèle la classe." },
    { id: "localisation", chapter: "direct", title: "Localisation de la cause", view: "duo", live: true, observe: "localisation",
      note: "Quand SW-SEC passe au rang 1, la barre l'indique avec son délai. Ce n'est garanti à aucune fenêtre précise : cela dépend notamment du moment où la panne tombe dans la fenêtre de 16 s." },
    { id: "retablissement", chapter: "direct", title: "Rétablissement", view: "duo", live: true, action: "retablir",
      note: "Je rallume SW-SEC depuis la régie." },
    { id: "nouvelles-fenetres", chapter: "direct", title: "Les fenêtres suivantes", view: "duo", live: true, observe: "sain",
      note: "Une alerte peut encore suivre le rétablissement ; explication possible : la fenêtre mêle la panne et le retour. Une fenêtre sans alerte suit en général, sans délai garanti. Sans alerte veut dire aucune panne détectée sur les mesures disponibles, pas un bon état démontré." },
    { id: "bilan", chapter: "direct", title: "Bilan des délais mesurés", view: "duo", live: true, observe: "delais",
      note: "Les délais de ce cycle partent de la fin de l'application de la commande sur la VM et s'arrêtent à la réception de la fenêtre ; l'intervalle couvre la durée d'application et l'incertitude d'horloge. En DT-04, le départ était le début de l'application : environ 5,7–5,9 s jusqu'à la première alerte et 21,8–21,9 s jusqu'à SW-SEC en tête. Les deux séries ne se comparent pas directement, et quelques cycles ne font pas une distribution. Arrêter la session depuis la régie à la fin." },
  ];

  // ================================================================== Soutenance (defense demonstration)
  // The short demonstration played between the last two slides of the defense. Same fields as above, plus:
  //   code      short step code shown to the presenter (D01…, R1…)
  //   say       what to say, two or three short sentences (presenter window only, never on the projected screen)
  //   do        what the presenter does on this step
  //   fallback  what to do when the step does not go as expected (live steps)
  //   unav      show, under the live verdict, the usages whose measures did not arrive (never as a service down)
  // The fallback chapter replays the recorded windows of the same SW-SEC fault, announced as a replay.
  const DEFENSE_CHAPTERS = [
    { id: "jumeau", name: "Le jumeau numérique", short: "Jumeau" },
    { id: "services", name: "Services métier", short: "Services" },
    { id: "direct", name: "Diagnostic en direct", short: "Direct" },
    { id: "secours", name: "Secours : rejeu enregistré", short: "Secours" },
  ];
  // The 2D framing of SW-SEC and its hosts (the security post and the three cameras), before any alert.
  const SEC = ["SW-SEC", "PC-SEC", "CAM-ENTREE", "CAM-PARKING", "CAM-GALERIE"];
  const DEFENSE_SEQUENCES = [
    { id: "d-centre", code: "D01", chapter: "jumeau", title: "Le centre commercial", view: "3d", frame: { zone: "all" },
      say: "Voici le jumeau numérique du centre commercial que nous avons conçu : le bâtiment, ses zones et son accès Internet simulé. C'est la même infrastructure que dans Packet Tracer, vue comme un bâtiment.",
      do: "Laisser la vue ; au besoin, montrer une zone à la souris." },
    { id: "d-reseau", code: "D02", chapter: "jumeau", title: "Du bâtiment au réseau", view: "duo", sel: "SW-SEC", frame: { ids: SEC },
      say: "Un même équipement existe dans les deux vues : SW-SEC, le switch du poste de sécurité, ici dans le bâtiment et là dans la topologie. Trait plein : émulé et mesuré dans la VM ; pointillé : conception seulement, jamais vu par le modèle. Retenez SW-SEC.",
      do: "Montrer SW-SEC à gauche puis à droite." },
    { id: "d-paiement-nat", code: "D03", chapter: "services", title: "Paiement : traduction d'adresse", view: "3d", trial: { mode: "rec", step: 2 },
      say: "Essai enregistré le 5 décembre, rejoué avec ses captures. La transaction de la caisse POS-A sort par R-EDGE : avant le routeur, l'adresse source est 10.20.31.10 ; après, 198.51.100.2. Le compteur de la règle NAT passe de 0 à 1.",
      do: "Laisser l'étape se jouer ; « Voir la preuve » seulement si on vous la demande." },
    { id: "d-paiement-ok", code: "D04", chapter: "services", title: "Paiement confirmé", view: "3d", trial: { mode: "rec", step: 3 },
      say: "Suite du même essai enregistré : le service de paiement externe reçoit la requête depuis l'adresse traduite, l'accepte, et la caisse confirme avec la même référence. Le service fonctionne de bout en bout.",
      do: "Laisser l'étape se jouer." },
    { id: "d-parking", code: "D05", chapter: "services", title: "Parking : réseau coupé", view: "3d", trial: { mode: "park", step: 1 },
      say: "Essai enregistré : la liaison du parking vers le réseau est coupée. PC-SEC ne joint plus la passerelle IoT, mais un badge autorisé ouvre quand même la barrière : l'automatisme est local. La supervision à distance revient avec le réseau.",
      do: "Laisser l'étape se jouer." },
    { id: "d-video", code: "D06", chapter: "services", title: "Vidéosurveillance", view: "3d", trial: { mode: "cam", step: 4 },
      say: "Essai enregistré : l'image de la caméra d'entrée passe par SW-SEC, la distribution et la salle serveurs jusqu'à l'enregistreur, puis le poste de sécurité la consulte. Même empreinte à la caméra, au NVR et à PC-SEC. Ce chemin passe par SW-SEC : c'est lui que nous allons arrêter, en direct.",
      do: "Laisser l'étape se jouer ; l'empreinte reste dans « Voir la preuve »." },
    { id: "d-direct", code: "D07", chapter: "direct", title: "Le réseau en direct", view: "duo", live: true, observe: "a_jour", frame: { zone: "all", ids: SEC },
      say: "À partir d'ici, c'est le direct. Toutes les 16 secondes, la VM envoie une fenêtre de mesures et le modèle la diagnostique. Il ne voit que ces mesures, jamais mes clics dans la régie. Aucune panne détectée pour l'instant, sur les mesures disponibles.",
      do: "Vérifier « Données à jour » et une fenêtre sans alerte avant de continuer.",
      fallback: "Données périmées, flux interrompu ou alerte en cours : attendre une fenêtre ; si rien ne vient, passer au rejeu de secours (Alt+4)." },
    { id: "d-injection", code: "D08", chapter: "direct", title: "Injection de panne", view: "duo", live: true, action: "panne", frame: { zone: "all", ids: SEC },
      say: "J'éteins SW-SEC depuis la régie. C'est mon clic qui le fait, la présentation ne le fera jamais à ma place.",
      do: "Cliquer « Injecter SW-SEC » dans la régie, puis attendre « appliquée ».",
      fallback: "Refusée ou non confirmée : lire le message de la régie ; sans confirmation, ne pas conclure et passer au rejeu (Alt+4)." },
    { id: "d-detection", code: "D09", chapter: "direct", title: "Détection", view: "duo", live: true, observe: "alerte", frame: { zone: "all", ids: SEC },
      say: "Une fenêtre est jugée anormale : c'est la détection. Identifier la cause est une autre tâche. La première hypothèse peut viser autre chose que SW-SEC ; explication possible, non démontrée : la panne ne couvre qu'une partie de cette fenêtre. On la lit telle quelle.",
      do: "Attendre la première alerte ; lire les hypothèses telles qu'elles sont.",
      fallback: "La barre signale « Pas d'alerte après 2 fenêtres reçues depuis l'injection » : le dire tel quel, rétablir, puis passer au rejeu (Alt+4)." },
    { id: "d-localisation", code: "D10", chapter: "direct", title: "Localisation et impact", view: "duo", live: true, observe: "localisation", unav: true, frame: { zone: "all", ids: SEC },
      say: "Le modèle classe les causes candidates. Lire le classement tel qu'il est affiché : SW-SEC y figure ou non, à un rang ou à un autre. Les mesures qui n'arrivent plus, vidéo et consultation par exemple, sont cohérentes avec la panne, mais une mesure absente ne prouve pas à elle seule qu'un service est tombé.",
      do: "Lire le Top-3 et les mesures non reçues ; ne rien annoncer avant que ce soit affiché.",
      fallback: "SW-SEC pas au rang 1 : le dire, montrer s'il figure dans le Top-3 et à quel rang (ou qu'il n'y figure pas), rappeler que le modèle classe sans certitude, puis rétablir." },
    { id: "d-retablissement", code: "D11", chapter: "direct", title: "Rétablissement", view: "duo", live: true, action: "retablir", frame: { zone: "all", ids: SEC },
      say: "Je demande le rallumage de SW-SEC ; la régie dit quand la VM l'a appliqué. La fenêtre qui contient le rétablissement peut encore donner une alerte ; on attend les suivantes.",
      do: "Cliquer « Rétablir » dans la régie, puis suivre les fenêtres suivantes.",
      fallback: "Rétablissement non confirmé : cliquer de nouveau « Rétablir » ; s'il reste non confirmé, « Arrêter » démonte le réseau émulé." },
    { id: "d-bilan", code: "D12", chapter: "direct", title: "Bilan du cycle", view: "duo", live: true, observe: "bilan", frame: { zone: "all", ids: SEC },
      say: "Lire le verdict de la dernière fenêtre tel qu'il est : sans alerte, aucune panne détectée à nouveau, sur les mesures disponibles ; encore en alerte, le dire. Voici les délais mesurés de ce cycle. Je reviens à la présentation pour conclure.",
      do: "Montrer les délais du cycle, puis revenir au diaporama (Alt+Tab).",
      fallback: "La barre indique « fenêtre n° … en alerte » : attendre la fenêtre suivante ; si l'alerte persiste, le dire tel quel et conclure sans annoncer de retour à la normale." },
    // ------------------------------------------------------------------ fallback: the recorded windows of the same fault
    { id: "r-avant", code: "R1", chapter: "secours", title: "Rejeu : avant la panne", view: "duo", replay: { sc: "parcours", fen: 1 },
      say: "Le direct n'est pas disponible : je montre le même scénario enregistré sur la VM pendant la campagne d'essais. Le modèle tourne maintenant sur ces fenêtres, mais le réseau, lui, ne tourne pas. Première fenêtre : pas d'alerte.",
      do: "Annoncer clairement le rejeu." },
    { id: "r-panne", code: "R2", chapter: "secours", title: "Rejeu : la panne", view: "duo", replay: { sc: "parcours", fen: 2 },
      say: "Fenêtre enregistrée pendant la panne de SW-SEC : alerte, puis les hypothèses classées par le modèle.",
      do: "Lire les hypothèses affichées." },
    { id: "r-apres", code: "R3", chapter: "secours", title: "Rejeu : après le rétablissement", view: "duo", replay: { sc: "parcours", fen: 3 },
      say: "Fenêtre enregistrée après le rétablissement : plus d'alerte, sur les mesures disponibles. Fin du rejeu, retour à la présentation.",
      do: "Revenir au diaporama." },
  ];
  // For the questions: sequences of the complete tour, reached from the defense map.
  const DEFENSE_QUESTIONS = [
    { id: "perimetre", label: "Périmètre émulé" }, { id: "paiement-essai-vlan", label: "Paiement : VLAN sur le trunk" },
    { id: "parking-essai-distant", label: "Parking : commande distante" }, { id: "camera-essai-routage", label: "Vidéo : routage par DSW-1" },
    { id: "paire", label: "Causes indiscernables" }, { id: "aveugle", label: "Diagnostic à l'aveugle" },
    { id: "verite", label: "La vérité terrain" }, { id: "modele", label: "Le modèle" },
  ];

  return { CHAPTERS, SEQUENCES, DEFENSE: { CHAPTERS: DEFENSE_CHAPTERS, SEQUENCES: DEFENSE_SEQUENCES, QUESTIONS: DEFENSE_QUESTIONS } };
});
