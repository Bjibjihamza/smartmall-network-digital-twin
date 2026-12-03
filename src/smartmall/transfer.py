"""Helpers for the SMALL -> LARGE transfer (contract p4-transfer-v5-small-to-large).

``src/smartmall/gnn.py`` is frozen and fits standardization and scores on one dataset. Transfer needs
two things it cannot do, added here without changing it:

- ``fit_stats`` / ``node_tensor_from_stats``: standardization statistics fitted on one dataset and
  applied to another. With statistics from the same dataset this reproduces ``gnn.node_tensor``.
- ``fit_predict_transfer``: train a CandidateNet with one propagation operator (SMALL A_hat) and score
  inputs with another (LARGE A_hat). With the same operator this reproduces ``gnn.fit_predict``.
"""
import copy

import numpy as np

from smartmall import gnn as G

LABEL_FIELDS = ("active", "target", "group", "ee", "rule_covered")


def fit_stats(D, MD, fit_idx):
    """Per block (dev, end, link): mean and std of the observed values of D[fit_idx] (gnn._stats)."""
    return {k: G._stats(D[k], MD[k], fit_idx) for k in ("dev", "end", "link")}


def node_tensor_from_stats(D, MD, node_kind, iface_dev, iface_link, stats):
    """Node input [S, C, 39] exactly as gnn.node_tensor, with the standardization ``stats`` given."""
    S, nd, Fd = D["dev"].shape
    nl, Fl = D["link"].shape[1:]
    Fe = D["end"].shape[2]
    C = nd + nl
    z = {k: G._std(D[k], MD[k], *stats[k]) for k in ("dev", "end", "link")}
    kind = np.zeros((S, C, 3))
    kind[:, np.arange(C), node_kind] = 1.0
    own_dev = np.zeros((S, C, 2 * Fd))
    own_dev[:, :nd] = np.concatenate([z["dev"], MD["dev"]], 2)
    own_link = np.zeros((S, C, 2 * Fl))
    own_link[:, nd:] = np.concatenate([z["link"], MD["link"]], 2)
    ends = [[] for _ in range(C)]
    for i, (dv, lk) in enumerate(zip(iface_dev, iface_link)):
        ends[dv].append(i)
        ends[lk].append(i)
    inc = np.zeros((S, C, 3 * Fe))
    Me = MD["end"].astype(float)
    for c, e in enumerate(ends):
        if not e:
            continue
        v, m = z["end"][:, e], Me[:, e]
        n = m.sum(1)
        inc[:, c, :Fe] = np.divide(v.sum(1), n, out=np.zeros_like(n), where=n > 0)
        inc[:, c, Fe:2 * Fe] = np.abs(v).max(1)
        inc[:, c, 2 * Fe:] = n / len(e)
    return np.concatenate([kind, own_dev, own_link, inc], 2)


def fit_predict_transfer(X_tr, y_tr, P_tr, targets, params, budget, seed):
    """Train as gnn.fit_predict with operator P_tr, then score each (X, P) in ``targets`` with its own operator.

    Returns ([logits per target], final training loss)."""
    torch = G._torch()
    torch.manual_seed(seed)
    model = G.build(X_tr.shape[2], budget["hidden"], params["layers"], budget["dropout"], P_tr)
    opt = torch.optim.Adam(model.parameters(), lr=budget["learning_rate"], weight_decay=params["weight_decay"])
    x = torch.as_tensor(X_tr, dtype=torch.float64)
    y = torch.as_tensor(y_tr, dtype=torch.long)
    loss_fn = torch.nn.CrossEntropyLoss()
    model.train()
    for _ in range(budget["epochs"]):
        opt.zero_grad()
        loss = loss_fn(model(x), y)
        loss.backward()
        opt.step()
    model.eval()
    out = []
    with torch.no_grad():
        for X, P in targets:
            model.P = torch.as_tensor(P, dtype=torch.float64)
            out.append(model(torch.as_tensor(X, dtype=torch.float64)).numpy())
    return out, float(loss.item())


class LabelFree:
    """Wraps an export ``Data`` object without its label fields: reading one raises AttributeError."""

    def __init__(self, data):
        self.__dict__["_d"] = data

    def __getattr__(self, name):
        if name in LABEL_FIELDS:
            raise AttributeError(f"label field {name!r} is not available to LARGE feature builders")
        return getattr(self.__dict__["_d"], name)


def label_free_copy(data):
    """Shallow copy of ``data`` with the label fields deleted (for code that reads attributes directly)."""
    d = copy.copy(data)
    for f in LABEL_FIELDS:
        if f in d.__dict__:
            delattr(d, f)
    return d


def permutation(nd, nl, seed):
    """A relabelling of the candidates that keeps devices first and links after (as the exports order them)."""
    rng = np.random.default_rng(seed)
    return np.concatenate([rng.permutation(nd), nd + rng.permutation(nl)])
