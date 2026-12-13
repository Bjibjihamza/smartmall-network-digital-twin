/* SmartMall Enterprise: shared inventory of the design topology (docs/enterprise_study/TOPOLOGY_PROPOSAL.md v1,
 * TARGET_CATALOG.md). One source of truth for the 3D view, the 2D view, the info panel and the tests.
 * Works in the browser (window.SMInventory) and in node (require). No DOM here.
 *
 * Stable identifiers: network nodes keep the names of the proposal; links are named by role
 * (ACC-<host>, UP1-<switch> to DSW-1, UP2-<switch> to DSW-2, TRUNK, EDGE-1, EDGE-2, WAN, EXT).
 * World coordinates are metres: x grows east, y grows south, z grows up.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.SMInventory = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Network zones of TARGET_CATALOG.md §2 (what a device belongs to).
  const ZONES = {
    ADM: { name: "Administration", color: "#5b7db1" },
    NORD: { name: "Galerie nord", color: "#c2185b" },
    SUD: { name: "Galerie sud", color: "#e07b24" },
    OPS: { name: "Exploitation", color: "#6a4c93" },
    SRV: { name: "Salle serveurs", color: "#2e6f95" },
    WIFI: { name: "Wi-Fi visiteurs", color: "#0f8b8d" },
    SEC: { name: "Sécurité", color: "#b23a48" },
    IOT: { name: "Bâtiment / IoT", color: "#6b8f23" },
    COEUR: { name: "Cœur du réseau", color: "#24435e" },
    BORD: { name: "Bordure (sortie Internet)", color: "#7a5230" },
    EXT: { name: "Internet simulé (hors candidats)", color: "#7d7d7d" },
  };

  // Architectural spaces drawn in the 3D view; `focus` areas are the zoom presets.
  const AREAS = [
    { id: "admin", name: "Administration", kind: "office", rect: [14, 2, 23, 13], zone: "ADM", focus: true },
    { id: "shopA", name: "Boutique A", sign: "Boutique A · Mode", kind: "shop", rect: [23, 2, 31, 13], zone: "NORD", brand: "#c2185b" },
    { id: "closetN", name: "Local technique nord", kind: "closet", rect: [31, 2, 33, 6], zone: "NORD" },
    { id: "atriumN", name: "Atrium", kind: "atrium", rect: [33, 2, 41, 13], zone: null },
    { id: "shopC", name: "Boutique C", sign: "Boutique C · Électronique", kind: "shop", rect: [41, 2, 49, 13], zone: "NORD", brand: "#1565c0" },
    { id: "ops", name: "Exploitation", kind: "office", rect: [49, 2, 57, 13], zone: "OPS", focus: true },
    { id: "srvroom", name: "Salle serveurs", kind: "server", rect: [57, 2, 68, 13], zone: "SRV", focus: true },
    { id: "iotroom", name: "Local technique IoT", kind: "closet", rect: [14, 13, 19, 23], zone: "IOT" },
    { id: "promenade", name: "Circulation centrale", kind: "promenade", rect: [19, 13, 68, 23], zone: null },
    { id: "secpost", name: "Poste de sécurité", kind: "security", rect: [14, 23, 23, 34], zone: "SEC", focus: true },
    { id: "shopB", name: "Boutique B", sign: "Boutique B · Artisanat", kind: "shop", rect: [23, 23, 31, 34], zone: "SUD", brand: "#e07b24" },
    { id: "closetS", name: "Local technique sud", kind: "closet", rect: [31, 30, 33, 34], zone: "SUD" },
    { id: "entrance", name: "Entrée", kind: "entrance", rect: [33, 23, 41, 34], zone: null },
    { id: "shopD", name: "Boutique D", sign: "Boutique D · Café & livres", kind: "shop", rect: [41, 23, 49, 34], zone: "SUD", brand: "#2e7d32" },
    { id: "food", name: "Restauration", kind: "food", rect: [49, 23, 68, 34], zone: "WIFI" },
    { id: "parking", name: "Parking", kind: "parking", rect: [6, 37, 68, 53], zone: null },
    { id: "internet", name: "Internet simulé", kind: "internet", rect: [72, -9, 86, 3], zone: "EXT" },
  ];

  // Zoom presets: [x0, y0, x1, y1] in world metres, with a readable title for the jury.
  const VIEWS = [
    { id: "all", name: "Vue générale", rect: [0, -9, 86, 53] },
    { id: "entree", name: "Entrée et circulation", rect: [26, 13, 48, 37] },
    { id: "nord", name: "Galerie nord", rect: [22, 1, 50, 16] },
    { id: "sud", name: "Galerie sud", rect: [22, 21, 50, 36] },
    { id: "serveurs", name: "Salle serveurs et cœur", rect: [48, 0, 70, 15] },
    { id: "securite", name: "Poste de sécurité", rect: [12, 20, 26, 36] },
    { id: "parking", name: "Parking et IoT", rect: [0, 12, 30, 50] },
    { id: "restauration", name: "Restauration et Wi-Fi", rect: [44, 14, 70, 36] },
    { id: "admin", name: "Administration", rect: [12, 0, 25, 15] },
    { id: "internet", name: "Internet simulé", rect: [56, -10, 88, 6] },
    { id: "r-caisse", name: "Caisse vers le cœur", rect: [22, 0, 68, 15], route: true },
    { id: "r-camera", name: "Caméra vers l'enregistreur", rect: [13, 1, 69, 35], route: true },
  ];

  // kind: router | l3switch | switch | pc | pos | server | ap | camera | printer | gateway | cloudsrv
  // src: provenance in the study ([F] Cisco mock-up and CDC, [HC-xx] design hypothesis of the proposal).
  const N = (id, kind, label, func, zone, area, pos, extra) =>
    Object.assign({ id, kind, label, func, zone, area, pos }, extra || {});

  const NODES = [
    N("SRV-EXTERNAL", "cloudsrv", "Serveur externe simulé",
      "Héberge deux usages distincts : le service de paiement des caisses et le Web/DNS des visiteurs.",
      "EXT", "internet", [80.5, -3.5, 0], { src: "[F]", usages: ["PAY", "WEB"], candidate: false }),
    N("R-ISP", "router", "Routeur du fournisseur", "Simule le fournisseur d'accès Internet.",
      "EXT", "internet", [75.5, -3.5, 0], { src: "[F]", candidate: false }),
    N("R-EDGE", "router", "Routeur de bordure", "Sortie Internet du centre, traduction d'adresses (NAT).",
      "BORD", "srvroom", [58.6, 3.4, 0], { src: "[F]" }),
    N("DSW-1", "l3switch", "Distribution principale",
      "Cœur du réseau : racine du spanning tree et passerelle active (HSRP) de tous les VLAN.",
      "COEUR", "srvroom", [60.8, 3.4, 0], { src: "[F]", mgmt: "10.20.90.2" }),
    N("DSW-2", "l3switch", "Distribution de secours",
      "Cœur du réseau : passerelle de secours (HSRP standby). Reçoit les uplinks de secours.",
      "COEUR", "srvroom", [63.0, 3.4, 0], { src: "[F]", mgmt: "10.20.90.3" }),
    N("SW-ADM", "switch", "Switch administration", "Raccorde les bureaux et la borne Wi-Fi du personnel.",
      "ADM", "admin", [15.2, 3.2, 0], { src: "[F]", mgmt: "10.20.90.11" }),
    N("SW-COM-N", "switch", "Switch galerie nord", "Raccorde les boutiques A et C et leurs caisses.",
      "NORD", "closetN", [32.0, 3.4, 0], { src: "[HC-01]", mgmt: "10.20.90.12" }),
    N("SW-COM-S", "switch", "Switch galerie sud", "Raccorde les boutiques B et D et leurs caisses.",
      "SUD", "closetS", [32.0, 32.4, 0], { src: "[HC-01]", mgmt: "10.20.90.16" }),
    N("SW-OPS", "switch", "Switch exploitation", "Raccorde le poste du technicien et l'imprimante.",
      "OPS", "ops", [50.2, 3.2, 0], { src: "[F]", mgmt: "10.20.90.13" }),
    N("SW-SRV", "switch", "Switch salle serveurs", "Raccorde les serveurs internes et l'enregistreur vidéo.",
      "SRV", "srvroom", [65.2, 3.4, 0], { src: "[HC-02]", mgmt: "10.20.90.17" }),
    N("SW-WIFI", "switch", "Switch Wi-Fi visiteurs", "Raccorde les deux bornes Wi-Fi des visiteurs.",
      "WIFI", "food", [66.6, 24.4, 0], { src: "[F]", mgmt: "10.20.90.14" }),
    N("SW-SEC", "switch", "Switch sécurité", "Raccorde le poste de sécurité et les trois caméras.",
      "SEC", "secpost", [15.2, 24.4, 0], { src: "[HC-03]", mgmt: "10.20.90.15" }),
    N("SW-IOT", "switch", "Switch bâtiment / IoT", "Raccorde la passerelle IoT du bâtiment et du parking.",
      "IOT", "iotroom", [15.2, 14.6, 0], { src: "[HC-03]", mgmt: "10.20.90.18" }),

    N("PC-ADM1", "pc", "Poste de direction", "Intranet, messagerie, DNS interne.", "ADM", "admin", [17.2, 6.0, 0.75], { vlan: 10, src: "[F]" }),
    N("PC-ADM2", "pc", "Poste du personnel administratif", "Intranet, messagerie, DNS interne.", "ADM", "admin", [20.6, 6.0, 0.75], { vlan: 10, src: "[F]" }),
    N("AP-STAFF", "ap", "Borne Wi-Fi du personnel", "Accès Wi-Fi du personnel, distinct des visiteurs.", "ADM", "admin", [18.8, 10.6, 2.6], { vlan: 55, src: "[F]" }),
    N("PC-SHOP-A", "pc", "Poste de la boutique A", "Web métier, FTP et messagerie vers SRV-APP.", "NORD", "shopA", [29.2, 4.4, 0.75], { vlan: 21, src: "[F]" }),
    N("POS-A", "pos", "Caisse de la boutique A", "Encaissement : échange avec le service de paiement externe.", "NORD", "shopA", [26.4, 9.6, 1.05], { vlan: 31, src: "[F]" }),
    N("PC-SHOP-C", "pc", "Poste de la boutique C", "Web métier, FTP et messagerie vers SRV-APP.", "NORD", "shopC", [47.2, 4.4, 0.75], { vlan: 23, src: "[HC-01]" }),
    N("POS-C", "pos", "Caisse de la boutique C", "Encaissement : échange avec le service de paiement externe.", "NORD", "shopC", [44.4, 9.6, 1.05], { vlan: 33, src: "[HC-01]" }),
    N("PC-SHOP-B", "pc", "Poste de la boutique B", "Web métier, FTP et messagerie vers SRV-APP.", "SUD", "shopB", [29.2, 31.0, 0.75], { vlan: 22, src: "[F]" }),
    N("POS-B", "pos", "Caisse de la boutique B", "Encaissement : échange avec le service de paiement externe.", "SUD", "shopB", [26.4, 26.4, 1.05], { vlan: 32, src: "[F]" }),
    N("PC-SHOP-D", "pc", "Poste de la boutique D", "Web métier, FTP et messagerie vers SRV-APP.", "SUD", "shopD", [47.2, 31.0, 0.75], { vlan: 24, src: "[HC-01]" }),
    N("POS-D", "pos", "Caisse de la boutique D", "Encaissement : échange avec le service de paiement externe.", "SUD", "shopD", [44.4, 26.4, 1.05], { vlan: 34, src: "[HC-01]" }),
    N("PC-IT", "pc", "Poste du technicien IT", "Supervision : sondes vers les switches, passerelles et hôtes ; administration SSH.", "OPS", "ops", [52.6, 7.4, 0.75], { vlan: 40, src: "[F] ; supervision [HC-05]" }),
    N("PRN-OPS", "printer", "Imprimante d'exploitation", "Impression pour l'exploitation.", "OPS", "ops", [55.6, 4.0, 0], { vlan: 40, src: "[F]" }),
    N("SRV-APP", "server", "Serveur d'applications", "Web interne, FTP et messagerie.", "SRV", "srvroom", [59.4, 8.4, 0], { vlan: 60, src: "[F]" }),
    N("SRV-INFRA", "server", "Serveur d'infrastructure", "DHCP et DNS internes.", "SRV", "srvroom", [61.8, 8.4, 0], { vlan: 60, src: "[F]" }),
    N("NVR", "server", "Enregistreur vidéo central", "Enregistre les trois caméras ; consulté depuis PC-SEC.", "SRV", "srvroom", [64.2, 8.4, 0], { vlan: 80, src: "[HC-04]" }),
    N("AP-GUEST-A", "ap", "Borne Wi-Fi visiteurs (galerie)", "Wi-Fi des visiteurs dans la circulation centrale.", "WIFI", "promenade", [28.0, 18.0, 3.0], { vlan: 50, src: "[F]" }),
    N("AP-GUEST-B", "ap", "Borne Wi-Fi visiteurs (restauration)", "Wi-Fi des visiteurs dans l'espace de restauration.", "WIFI", "food", [58.5, 28.5, 3.0], { vlan: 50, src: "[F]" }),
    N("PC-SEC", "pc", "Poste de sécurité", "L'agent consulte les caméras et commande la barrière du parking.", "SEC", "secpost", [18.8, 28.0, 0.75], { vlan: 81, src: "[F]" }),
    N("CAM-ENTREE", "camera", "Caméra de l'entrée", "Filme l'entrée principale ; flux vers le NVR.", "SEC", "entrance", [38.6, 29.6, 3.0], { vlan: 80, src: "[F]" }),
    N("CAM-PARKING", "camera", "Caméra du parking", "Filme le parking ; flux vers le NVR.", "SEC", "parking", [40.0, 45.0, 4.2], { vlan: 80, src: "[F]" }),
    N("CAM-GALERIE", "camera", "Caméra de la galerie", "Filme la circulation centrale ; flux vers le NVR.", "SEC", "promenade", [46.0, 14.0, 3.0], { vlan: 80, src: "[HC-04]" }),
    N("IOT-GW", "gateway", "Passerelle IoT (contrôleur)", "Pilote en local le badge, la barrière, la fumée et la sirène ; relaie la commande distante.", "IOT", "iotroom", [16.4, 19.6, 0.9], { vlan: 70, src: "[F] ; rôle de contrôleur [HC-12]" }),
  ];

  // Devices local to IOT-GW: in the mock-up and the 3D view, but not network nodes and not counted.
  const LOCALS = [
    { id: "BADGE-PARKING", kind: "badge", label: "Lecteur de badge", func: "Ouvre la barrière en local pour un badge autorisé, même réseau coupé.", area: "parking", pos: [9.4, 39.3, 0], controller: "IOT-GW", src: "[HC-12]" },
    { id: "DOOR-PARKING", kind: "barrier", label: "Barrière du parking", func: "Barrière d'entrée, ouverte par badge ou par commande distante depuis PC-SEC.", area: "parking", pos: [12.4, 42.0, 0], controller: "IOT-GW", src: "[F] ; commande locale et distante [HC-12]" },
    { id: "CAPTEUR-PARKING", kind: "sensor", label: "Capteur de position de la barrière", func: "Indique si la barrière est ouverte ou fermée ; IOT-GW renvoie cette position à PC-SEC.", area: "parking", pos: [14.6, 44.7, 0], controller: "IOT-GW", src: "[HC-12]" },
    { id: "SMOKE-1", kind: "smoke", label: "Détecteur de fumée", func: "Déclenche la sirène par une règle locale du contrôleur.", area: "promenade", pos: [21.5, 15.5, 3.2], controller: "IOT-GW", src: "[F]" },
    { id: "SIREN-1", kind: "siren", label: "Sirène", func: "Activée en local par IOT-GW sur alarme fumée.", area: "promenade", pos: [21.5, 20.8, 3.0], controller: "IOT-GW", src: "[F]" },
  ];

  const ACCESS_OF = {
    "SW-ADM": ["PC-ADM1", "PC-ADM2", "AP-STAFF"],
    "SW-COM-N": ["PC-SHOP-A", "POS-A", "PC-SHOP-C", "POS-C"],
    "SW-COM-S": ["PC-SHOP-B", "POS-B", "PC-SHOP-D", "POS-D"],
    "SW-OPS": ["PC-IT", "PRN-OPS"],
    "SW-SRV": ["SRV-APP", "SRV-INFRA", "NVR"],
    "SW-WIFI": ["AP-GUEST-A", "AP-GUEST-B"],
    "SW-SEC": ["PC-SEC", "CAM-ENTREE", "CAM-PARKING", "CAM-GALERIE"],
    "SW-IOT": ["IOT-GW"],
  };
  const ACCESS_SWITCHES = Object.keys(ACCESS_OF);

  const LINKS = [
    { id: "EXT", a: "R-ISP", b: "SRV-EXTERNAL", kind: "external", zone: "EXT", candidate: false,
      state: "Internet simulé : hors du centre, non candidat au diagnostic" },
    { id: "WAN", a: "R-EDGE", b: "R-ISP", kind: "wan", zone: "BORD", state: "Accès Internet du centre (NAT sur R-EDGE)" },
    { id: "EDGE-1", a: "R-EDGE", b: "DSW-1", kind: "edge", zone: "BORD", state: "Transmet : route active vers DSW-1" },
    { id: "EDGE-2", a: "R-EDGE", b: "DSW-2", kind: "edge-backup", zone: "BORD", state: "Route de secours vers DSW-2 (utilisée si DSW-1 tombe)" },
    { id: "TRUNK", a: "DSW-1", b: "DSW-2", kind: "trunk", zone: "COEUR", state: "Trunk entre distributions : contrôle (spanning tree, HSRP) en régime normal" },
  ];
  for (const sw of ACCESS_SWITCHES) {
    const zone = NODES.find((n) => n.id === sw).zone;
    LINKS.push({ id: "UP1-" + sw, a: sw, b: "DSW-1", kind: "uplink", zone, state: "Chemin principal prévu : transmet (DSW-1 racine dans la conception)" });
    LINKS.push({ id: "UP2-" + sw, a: sw, b: "DSW-2", kind: "uplink-backup", zone, state: "Liaison de secours prévue : bloquée par le spanning tree, prend le relais si le chemin principal tombe" });
  }
  for (const sw of ACCESS_SWITCHES) {
    for (const h of ACCESS_OF[sw]) {
      LINKS.push({ id: "ACC-" + h, a: h, b: sw, kind: "access", zone: NODES.find((n) => n.id === h).zone, state: "Câble d'accès" });
    }
  }
  // candidate: inventoried target of the fault catalogue (docs/enterprise_study/TARGET_CATALOG.md, 77 elements). It is not
  // "ranked by the model": the frozen model's candidate causes cover 34 of them (viewer/enterprise/model_targets.js).
  for (const n of NODES) if (n.candidate === undefined) n.candidate = true;
  for (const l of LINKS) if (l.candidate === undefined) l.candidate = true;

  // Test clients of the VM (scripts/enterprise_integrated_trial.py, NS and VETH): namespaces attached to the bridge of a
  // Wi-Fi access point. Established: their access point, their VLAN, what the trial makes them do. Not established, so
  // not given: a physical place (not in the 3D view), a measure, a state, a diagnostic target. Not counted as nodes.
  const CLIENTS = [
    { id: "GUEST-1", kind: "client", label: "Client Wi-Fi visiteur (test)", ap: "AP-GUEST-A", vlan: 50,
      func: "Client de test de la VM : demande son adresse (DHCP), le DNS puis une page externe ; l'intranet lui est refusé par DSW-1.",
      src: "VM : scripts/enterprise_integrated_trial.py" },
    { id: "STAFF-1", kind: "client", label: "Client Wi-Fi du personnel (test)", ap: "AP-STAFF", vlan: 55,
      func: "Client de test de la VM : demande son adresse (DHCP), le DNS, puis obtient la page de l'intranet.",
      src: "VM : scripts/enterprise_integrated_trial.py" },
  ];
  const CLIENT_LINKS = CLIENTS.map((c) => ({ id: "WIFI-" + c.id, a: c.id, b: c.ap, kind: "wifi",
    state: "Association Wi-Fi émulée (veth vers le bridge de la borne), hors cibles du modèle" }));

  const LOCAL_LINKS = LOCALS.map((d) => ({ id: "LOC-" + d.id, a: d.id, b: d.controller, kind: "local",
    state: "Liaison locale au contrôleur, hors réseau (non comptée)" }));

  const USAGES = {
    PAY: { name: "Service de paiement simulé", who: "les 4 caisses (POS-A à POS-D)", via: "NAT de R-EDGE" },
    WEB: { name: "Web et DNS externes", who: "les visiteurs (bornes AP-GUEST-A et AP-GUEST-B)", via: "NAT de R-EDGE" },
  };

  const KIND_LABEL = {
    router: "Routeur", l3switch: "Switch de distribution (niveau 3)", switch: "Switch d'accès", pc: "Poste",
    pos: "Caisse", server: "Serveur", ap: "Borne Wi-Fi", camera: "Caméra", printer: "Imprimante",
    gateway: "Passerelle IoT", cloudsrv: "Serveur externe simulé", badge: "Lecteur de badge (local)",
    barrier: "Barrière (locale)", sensor: "Capteur (local)", smoke: "Détecteur (local)", siren: "Sirène (locale)",
    client: "Client Wi-Fi de test",
  };
  const LINK_LABEL = {
    external: "Lien Internet simulé", wan: "Lien WAN", edge: "Lien de bordure actif", "edge-backup": "Lien de bordure de secours",
    trunk: "Trunk entre distributions", uplink: "Uplink principal", "uplink-backup": "Uplink de secours", access: "Câble d'accès",
    local: "Liaison locale (hors réseau)", wifi: "Association Wi-Fi",
  };

  // Guided routes. `physical`: every cable the route shows; `functional`: ordered node paths of the planned traffic.
  // Each step frames its own objects (`view`, a world rect [x0, y0, x1, y1] in metres), selects the object it
  // presents (`sel`) and reveals only the cables (`links`) and traffic paths (`flows`, indexes) it explains.
  // Paths are deduced from the design (DSW-1 active, DSW-2 standby): "chemin principal prévu" and
  // "liaison de secours prévue".
  const PARCOURS = [
    {
      id: "caisse", name: "Caisse", select: "POS-A", view: "r-caisse",
      physical: ["ACC-POS-A", "UP1-SW-COM-N", "UP2-SW-COM-N"],
      functional: [{ name: "Paiement", path: ["POS-A", "SW-COM-N", "DSW-1", "R-EDGE", "R-ISP", "SRV-EXTERNAL"] }],
      steps: [
        { title: "La caisse au comptoir", sel: "POS-A", view: [23.6, 5.4, 30.6, 12.6], focus: ["POS-A"], links: [], flows: [],
          text: "Au comptoir de la boutique A (mode, galerie nord), la caisse POS-A encaisse les clients." },
        { title: "Le câble vers le switch", sel: "POS-A", view: [23.2, 1.4, 34.2, 12.4], focus: ["POS-A", "SW-COM-N"],
          links: ["ACC-POS-A"], flows: [],
          text: "Un câble d'accès relie POS-A au switch de la galerie nord, SW-COM-N, dans le local technique voisin." },
        { title: "Deux uplinks vers la distribution", sel: "SW-COM-N", view: [30, 0.6, 66, 9], focus: ["SW-COM-N", "DSW-1", "DSW-2"],
          links: ["ACC-POS-A", "UP1-SW-COM-N", "UP2-SW-COM-N"], flows: [],
          text: "SW-COM-N remonte au cœur par deux uplinks : vers DSW-1, chemin principal prévu, et vers DSW-2, liaison de secours prévue (bloquée tant que DSW-1 répond)." },
        { title: "Le paiement vers le service externe", sel: "SRV-EXTERNAL", view: [22, -9, 86, 13],
          focus: ["POS-A", "SW-COM-N", "DSW-1", "R-EDGE", "R-ISP", "SRV-EXTERNAL"],
          links: ["ACC-POS-A", "UP1-SW-COM-N", "UP2-SW-COM-N"], flows: [0],
          text: "Chemin principal prévu d'un paiement : POS-A → SW-COM-N → DSW-1 → R-EDGE (NAT) → R-ISP → service de paiement simulé sur SRV-EXTERNAL." },
      ],
    },
    {
      id: "camera", name: "Caméra", select: "CAM-ENTREE", view: "r-camera",
      physical: ["ACC-CAM-ENTREE", "UP1-SW-SEC", "UP2-SW-SEC", "UP1-SW-SRV", "UP2-SW-SRV", "ACC-NVR", "ACC-PC-SEC"],
      functional: [
        { name: "Vidéo", path: ["CAM-ENTREE", "SW-SEC", "DSW-1", "SW-SRV", "NVR"] },
        { name: "Consultation", path: ["PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"] },
      ],
      steps: [
        { title: "La caméra dans le bâtiment", sel: "CAM-ENTREE", view: [29, 24, 45, 39], focus: ["CAM-ENTREE"], links: [], flows: [],
          text: "CAM-ENTREE est fixée sur un mât dans le hall d'entrée, juste derrière le portail en arc : elle filme les visiteurs qui entrent." },
        { title: "Le câble vers le switch de sécurité", sel: "CAM-ENTREE", view: [13, 22, 42, 37], focus: ["CAM-ENTREE", "SW-SEC"],
          links: ["ACC-CAM-ENTREE"], flows: [],
          text: "Son câble d'accès rejoint le switch de sécurité SW-SEC, dans le poste de sécurité." },
        { title: "Les images vers l'enregistreur", sel: "NVR", view: [13, 1, 69, 35], focus: ["CAM-ENTREE", "SW-SEC", "DSW-1", "SW-SRV", "NVR"],
          links: ["ACC-CAM-ENTREE", "UP1-SW-SEC", "UP2-SW-SEC", "UP1-SW-SRV", "UP2-SW-SRV", "ACC-NVR"], flows: [0],
          text: "Les images rejoignent l'enregistreur central NVR, en salle serveurs. Chemin principal prévu : SW-SEC → DSW-1 → SW-SRV → NVR ; les uplinks vers DSW-2 sont les liaisons de secours prévues." },
        { title: "L'agent consulte les images", sel: "PC-SEC", view: [13, 1, 69, 35], focus: ["PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"],
          links: ["ACC-PC-SEC", "UP1-SW-SEC", "UP2-SW-SEC", "UP1-SW-SRV", "UP2-SW-SRV", "ACC-NVR"], flows: [1],
          text: "Au poste de sécurité, l'agent lit les images sur PC-SEC. Chemin principal prévu : PC-SEC → SW-SEC → DSW-1 → SW-SRV → NVR." },
      ],
    },
    {
      id: "parking", name: "Parking", select: "DOOR-PARKING", view: "parking",
      physical: ["LOC-BADGE-PARKING", "LOC-DOOR-PARKING", "LOC-CAPTEUR-PARKING", "ACC-IOT-GW", "UP1-SW-IOT", "UP2-SW-IOT",
                 "ACC-PC-SEC", "UP1-SW-SEC", "UP2-SW-SEC"],
      functional: [
        { name: "Commande distante", path: ["PC-SEC", "SW-SEC", "DSW-1", "SW-IOT", "IOT-GW"] },
        { name: "Retour de position", path: ["IOT-GW", "SW-IOT", "DSW-1", "SW-SEC", "PC-SEC"] },
      ],
      steps: [
        { title: "Lecteur, barrière et capteur", sel: "BADGE-PARKING", view: [6.5, 37, 16.5, 46.5],
          focus: ["BADGE-PARKING", "DOOR-PARKING", "CAPTEUR-PARKING"], links: [], flows: [],
          text: "À l'entrée du parking : la borne de badge à hauteur du conducteur, la barrière et le capteur qui indique sa position." },
        { title: "Reliés en local à IOT-GW", sel: "IOT-GW", view: [6, 13, 21, 47],
          focus: ["BADGE-PARKING", "DOOR-PARKING", "CAPTEUR-PARKING", "IOT-GW"],
          links: ["LOC-BADGE-PARKING", "LOC-DOOR-PARKING", "LOC-CAPTEUR-PARKING"], flows: [],
          text: "Les trois dépendent en local du contrôleur IOT-GW, sans câble réseau : un badge autorisé ouvre la barrière même si le réseau est coupé." },
        { title: "Commande distante depuis PC-SEC", sel: "PC-SEC", view: [5, 0, 64, 47],
          focus: ["PC-SEC", "SW-SEC", "DSW-1", "SW-IOT", "IOT-GW", "DOOR-PARKING"],
          links: ["ACC-PC-SEC", "UP1-SW-SEC", "UP2-SW-SEC", "UP1-SW-IOT", "UP2-SW-IOT", "ACC-IOT-GW", "LOC-DOOR-PARKING"], flows: [0],
          text: "L'agent ouvre la barrière depuis PC-SEC. Chemin principal prévu : PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW ; les uplinks vers DSW-2 sont les liaisons de secours prévues." },
        { title: "Retour de position", sel: "CAPTEUR-PARKING", view: [5, 0, 64, 47],
          focus: ["CAPTEUR-PARKING", "IOT-GW", "SW-IOT", "DSW-1", "SW-SEC", "PC-SEC"],
          links: ["LOC-CAPTEUR-PARKING", "ACC-IOT-GW", "UP1-SW-IOT", "UP2-SW-IOT", "UP1-SW-SEC", "UP2-SW-SEC", "ACC-PC-SEC"], flows: [1],
          text: "Le capteur dit si la barrière est ouverte ou fermée ; IOT-GW renvoie cette position à PC-SEC par le même chemin principal prévu." },
      ],
    },
  ];

  const byId = {};
  for (const n of NODES) byId[n.id] = Object.assign({ type: "node" }, n);
  for (const d of LOCALS) byId[d.id] = Object.assign({ type: "local", zone: "IOT", candidate: false }, d);
  for (const l of LINKS) byId[l.id] = Object.assign({ type: "link" }, l);
  for (const l of LOCAL_LINKS) byId[l.id] = Object.assign({ type: "link", zone: "IOT", candidate: false }, l);
  for (const c of CLIENTS) byId[c.id] = Object.assign({ type: "client", zone: byId[c.ap].zone, candidate: false }, c);
  for (const l of CLIENT_LINKS) byId[l.id] = Object.assign({ type: "link", zone: byId[l.b].zone, candidate: false }, l);

  function get(id) { return byId[id] || null; }
  function allLinks() { return LINKS.concat(LOCAL_LINKS); }
  function linksOf(id) { return allLinks().filter((l) => l.a === id || l.b === id); }
  // Wired links plus the Wi-Fi associations of the VM test clients (for the equipment card and the highlight).
  function linksAround(id) { return allLinks().concat(CLIENT_LINKS).filter((l) => l.a === id || l.b === id); }
  function other(l, id) { return l.a === id ? l.b : l.a; }
  function linkBetween(a, b) { return allLinks().find((l) => (l.a === a && l.b === b) || (l.a === b && l.b === a)) || null; }

  /** Links along an ordered node path (throws on a gap, so routes stay honest). */
  function pathLinks(path) {
    const out = [];
    for (let i = 0; i + 1 < path.length; i++) {
      const l = linkBetween(path[i], path[i + 1]);
      if (!l) throw new Error("no link between " + path[i] + " and " + path[i + 1]);
      out.push(l.id);
    }
    return out;
  }

  /** Short sentence on how an element joins the network, for the info panel. */
  function connection(id) {
    const e = get(id);
    if (!e) return [];
    if (e.type === "link") return [{ text: LINK_LABEL[e.kind] + " entre " + e.a + " et " + e.b, link: e.id }];
    return linksAround(id).map((l) => ({ link: l.id, peer: other(l, id), kind: l.kind,
      text: LINK_LABEL[l.kind] + " vers " + other(l, id) }));
  }

  function counts() {
    const nodes = NODES.length, links = LINKS.length;
    const candidates = NODES.filter((n) => n.candidate).length + LINKS.filter((l) => l.candidate).length;
    const uplinks = LINKS.filter((l) => l.kind === "uplink" || l.kind === "uplink-backup").length;
    return { nodes, links, elements: nodes + links, candidates, uplinks, locals: LOCALS.length };
  }

  return { ZONES, AREAS, VIEWS, NODES, LOCALS, CLIENTS, CLIENT_LINKS, LINKS, LOCAL_LINKS, USAGES, KIND_LABEL, LINK_LABEL, PARCOURS,
           ACCESS_OF, ACCESS_SWITCHES, get, allLinks, linksOf, linksAround, other, linkBetween, pathLinks, connection, counts };
});
