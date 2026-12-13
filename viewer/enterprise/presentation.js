/* SmartMall DT-05: presentation mode. Five steps over the real application (3D building, 2D network, business usages,
 * diagnostic replay, live diagnostic), entered and left at will, with the presenter's keys. Pure functions, shared by
 * the viewer and the tests.
 *
 * A step only arranges what is on screen (view, panel, legend, which diagnostic source is shown). It never sends an
 * operator action: injecting, restoring, suspending or stopping stays a click of the presenter in the control room.
 * Going back to a step repeats nothing. Leaving the presentation keeps the application as it is.
 */
(function (root, factory) {
  const m = factory();
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMPresentation = m;
})(this, function () {
  "use strict";

  // source: which diagnostic the step shows ("none", "replay" or "live"). A change of source is a change of step,
  // and the step names say which one: "Rejeu" and "Direct" never share a step.
  const STEPS = [
    { id: "jumeau", name: "Jumeau numérique", short: "Jumeau", mode: "3d", panel: null, legend: false, source: "none" },
    { id: "reseau", name: "Infrastructure réseau", short: "Réseau", mode: "2d", panel: null, legend: true, source: "none" },
    { id: "services", name: "Services métier", short: "Services", mode: "3d", panel: "services", legend: false, source: "none", keepService: true },
    { id: "rejeu", name: "Diagnostic IA · rejeu", short: "Rejeu", mode: "duo", panel: "diag", legend: false, source: "replay" },
    { id: "direct", name: "Diagnostic IA · direct", short: "Direct", mode: "duo", panel: "diag", legend: false, source: "live", regie: true },
  ];
  const clamp = (i) => Math.max(0, Math.min(STEPS.length - 1, i | 0));

  // The step that matches what is already on screen when the presentation starts: nothing running is interrupted.
  function entryStep(s) {
    s = s || {};
    if (s.live) return 4;
    if (s.replay) return 3;
    if (s.service || s.route) return 2;
    if (s.mode === "2d") return 1;
    return 0;
  }

  // What to leave when going from one step to another (view states only, never the VM).
  function leaving(from, to) {
    const a = STEPS[clamp(from)], b = STEPS[clamp(to)];
    return {
      replay: b.source !== "replay",                       // the replay keeps its scenario and window for a later return
      live: b.source !== "live",                           // the stream display only: the VM session goes on untouched
      service: !b.keepService,                             // a running usage replay or route
      selection: a.id !== b.id,
    };
  }

  // Presenter keys. Returns null when the key is not for the presentation (or when typing in a field).
  //   P            enter or leave the presentation
  //   F            full screen on or off (presentation only)
  //   PageDown / PageUp   next or previous step (what presentation remotes send)
  //   Alt+1 … Alt+5       go to a step (by physical key: works on AZERTY and QWERTY)
  function key(ev, presenting) {
    const tag = ev.targetTag || "";
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || ev.ctrlKey || ev.metaKey) return null;
    if (ev.altKey) {
      const m = /^Digit([1-5])$/.exec(ev.code || "");
      return m && presenting ? { type: "go", step: Number(m[1]) - 1 } : null;
    }
    if (ev.key === "p" || ev.key === "P") return { type: "toggle" };
    if (!presenting) return null;
    if (ev.key === "f" || ev.key === "F") return { type: "fullscreen" };
    if (ev.key === "PageDown") return { type: "move", by: 1 };
    if (ev.key === "PageUp") return { type: "move", by: -1 };
    return null;
  }

  return { STEPS, clamp, entryStep, leaving, key };
});
