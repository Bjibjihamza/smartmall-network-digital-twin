"""P5 explainability helpers (contract p5-explain-cases-v1): one-window views of an export and evidence perturbations.

A ``Window`` holds the inputs of a single LARGE window (no labels). Perturbations change only that window:
- ``zero_value``: measured value set to 0, so delta = -(warm-up mean); mask unchanged;
- ``no_change``: delta set to 0 (the warm-up level); mask unchanged;
- ``unobserved``: value 0 and mask 0, as the exporter writes a missing measurement;
- ``swap_links``: the rows of two links and of their interface ends are exchanged (end 0 with end 0, end 1 with end 1).
The model inputs are then rebuilt from the window with the frozen builders, so training data, standardization
statistics and the propagation operator stay as they were.
"""
import copy

import numpy as np

BLOCKS = ("dev", "end", "link")


class Window:
    """The inputs of sample ``i`` of an export ``data`` as a one-sample export (S = 1)."""

    def __init__(self, data, i, structure):
        self.S, self.n_dev, self.n_links = 1, data.n_dev, data.n_links
        self.candidates, self.names = data.candidates, data.names
        self.node_kind, self.iface_dev, self.iface_link = data.node_kind, data.iface_dev, data.iface_link
        self.X = {k: data.X[k][i:i + 1].copy() for k in BLOCKS}
        self.D = {k: data.D[k][i:i + 1].copy() for k in BLOCKS}
        self.MD = {k: data.MD[k][i:i + 1].copy() for k in BLOCKS}
        self._structure = structure
        self.refresh()

    def refresh(self):
        self.V = {k: np.where(self.MD[k], self.D[k], 0.0) for k in BLOCKS}

    def structure(self):
        return self._structure(self)

    def copy(self):
        w = copy.copy(self)
        w.X, w.D, w.MD = ({k: v[k].copy() for k in BLOCKS} for v in (self.X, self.D, self.MD))
        w.refresh()
        return w


def link_ends(data, link, end_order):
    """Interface indices of ``link`` ordered by end (0, 1); ``end_order[i]`` is the end number of interface i."""
    c = data.candidates.index(link)
    ends = [i for i, lk in enumerate(data.iface_link) if lk == c]
    return sorted(ends, key=lambda i: end_order[i])


def elements(data, spec, features, end_order):
    """(block, row, feature columns) touched by a perturbation spec, for the named devices and links."""
    out = []
    for dv in spec.get("devices", []):
        cols = [data.names["dev"].index(f) for f in features.get("dev", [])]
        if cols:
            out.append(("dev", data.candidates.index(dv), cols))
    links = spec.get("links", [])
    if links == "all":
        links = data.candidates[data.n_dev:]
    for lk in links:
        if features.get("link"):
            out.append(("link", data.candidates.index(lk) - data.n_dev, [data.names["link"].index(f) for f in features["link"]]))
        if features.get("end"):
            cols = [data.names["end"].index(f) for f in features["end"]]
            out += [("end", e, cols) for e in link_ends(data, lk, end_order)]
    return out


def apply(w, op, elems=None, swap=None, end_order=None):
    """A perturbed copy of window ``w``."""
    p = w.copy()
    if op == "swap_links":
        a, b = swap
        ca, cb = p.candidates.index(a) - p.n_dev, p.candidates.index(b) - p.n_dev
        pairs = [("link", ca, cb)] + [("end", x, y) for x, y in zip(link_ends(p, a, end_order), link_ends(p, b, end_order))]
        for blk, x, y in pairs:
            for arr in (p.X, p.D, p.MD):
                arr[blk][0, [x, y]] = arr[blk][0, [y, x]]
    else:
        for blk, row, cols in elems:
            for c in cols:
                if op == "zero_value":
                    if p.MD[blk][0, row, c]:
                        p.D[blk][0, row, c] -= p.X[blk][0, row, c]
                        p.X[blk][0, row, c] = 0.0
                elif op == "no_change":
                    if p.MD[blk][0, row, c]:
                        p.X[blk][0, row, c] -= p.D[blk][0, row, c]
                        p.D[blk][0, row, c] = 0.0
                elif op == "unobserved":
                    p.X[blk][0, row, c] = p.D[blk][0, row, c] = 0.0
                    p.MD[blk][0, row, c] = False
                else:
                    raise ValueError(op)
    p.refresh()
    return p


def changed(w, p):
    """(block, row) of every element whose delta or mask differs between windows ``w`` and ``p``."""
    out = []
    for k in BLOCKS:
        diff = (w.D[k][0] != p.D[k][0]) | (w.MD[k][0] != p.MD[k][0])
        out += [(k, int(r)) for r in np.nonzero(diff.any(1))[0]]
    return out


class Support:
    """Observed range of every feature and the mask patterns per block, over one or more exports (inputs only)."""

    def __init__(self, exports):
        self.lo, self.hi, self.patterns = {}, {}, {}
        for k in BLOCKS:
            D = np.concatenate([e.D[k].reshape(-1, e.D[k].shape[2]) for e in exports])
            M = np.concatenate([e.MD[k].reshape(-1, e.MD[k].shape[2]) for e in exports])
            Dm = np.where(M, D, np.nan)
            with np.errstate(all="ignore"):
                self.lo[k], self.hi[k] = np.nanmin(Dm, 0), np.nanmax(Dm, 0)
            self.patterns[k] = {tuple(r) for r in np.unique(M, axis=0).astype(int).tolist()}

    def check(self, p, blk, row):
        """(mask pattern seen?, every observed value inside the observed range?) for one element of window ``p``."""
        m, d = p.MD[blk][0, row], p.D[blk][0, row]
        inside = bool(np.all(~m | ((d >= self.lo[blk] - 1e-9) & (d <= self.hi[blk] + 1e-9))))
        return tuple(m.astype(int).tolist()) in self.patterns[blk], inside


def softmax(s):
    e = np.exp(s - s.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)
