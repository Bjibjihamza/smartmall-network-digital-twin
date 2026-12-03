"""Plain-PyTorch GCN and matched local MLP for candidate localization (contract p4-gnn-v3).

Both models read the same node tensor [S, C, F] (one row per candidate: devices then links) and
output one logit per candidate. They differ in one operator only: each block multiplies the hidden
states by the fixed normalized incidence adjacency (GCN) or by the identity (local MLP), so the
parameter count is identical and the MLP scores every candidate from its own row.

The feature builder reads deltas and masks only; it never sees labels. Standardization statistics
come from the fitting samples passed to ``node_tensor``.
"""
import numpy as np

KINDS = ("switch", "host", "link")


# --------------------------------------------------------------------------------------- features
def _stats(D, M, idx):
    """Per-feature mean and std of D[idx] over observed entries (std < 1e-9 -> 1)."""
    Dn = np.where(M[idx], D[idx], np.nan).reshape(-1, D.shape[-1])
    mu = np.zeros(D.shape[-1])
    sd = np.ones(D.shape[-1])
    for f in range(D.shape[-1]):
        col = Dn[:, f][~np.isnan(Dn[:, f])]
        if col.size:
            mu[f] = col.mean()
            s = col.std()
            sd[f] = s if s >= 1e-9 else 1.0
    return mu, sd


def _std(D, M, mu, sd):
    return np.where(M, (D - mu) / sd, 0.0)


def node_tensor(D, MD, node_kind, iface_dev, iface_link, fit_idx):
    """Node input [S, C, 39] from deltas ``D`` and masks ``MD`` (dicts with keys dev, end, link).

    ``fit_idx``: sample indices whose observed values define the standardization."""
    S, nd, Fd = D["dev"].shape
    nl, Fl = D["link"].shape[1:]
    Fe = D["end"].shape[2]
    C = nd + nl
    z = {}
    for k in ("dev", "end", "link"):
        mu, sd = _stats(D[k], MD[k], fit_idx)
        z[k] = _std(D[k], MD[k], mu, sd)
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


def incidence_adjacency(edge_index, n_nodes):
    """A_hat = D^-1/2 (A + I) D^-1/2 of the undirected incidence graph."""
    A = np.zeros((n_nodes, n_nodes))
    A[edge_index[0], edge_index[1]] = 1.0
    A = np.maximum(A, A.T) + np.eye(n_nodes)
    d = A.sum(1) ** -0.5
    return d[:, None] * A * d[None, :]


# ----------------------------------------------------------------------------------------- models
def _torch():
    import torch
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    return torch


def build(in_dim, hidden, layers, dropout, P):
    """CandidateNet with propagation operator ``P`` (A_hat for the GCN, identity for the local MLP)."""
    torch = _torch()
    nn = torch.nn

    class CandidateNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.register_buffer("P", torch.as_tensor(P, dtype=torch.float64))
            self.inp = nn.Linear(in_dim, hidden)
            self.blocks = nn.ModuleList([nn.Linear(hidden, hidden) for _ in range(layers)])
            self.drop = nn.Dropout(dropout)
            self.out = nn.Linear(hidden, 1)

        def forward(self, x):                                   # x [B, C, F]
            h = torch.relu(self.inp(x))
            for lin in self.blocks:
                h = h + self.drop(torch.relu(lin(self.P @ h)))
            return self.out(h).squeeze(-1)                        # [B, C]

    return CandidateNet().double()


def fit_predict(X_tr, y_tr, X_te, P, params, budget, seed):
    """Train on active windows (X_tr [N, C, F], targets y_tr) and return logits for X_te [M, C, F]."""
    torch = _torch()
    torch.manual_seed(seed)
    model = build(X_tr.shape[2], budget["hidden"], params["layers"], budget["dropout"], P)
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
    with torch.no_grad():
        return model(torch.as_tensor(X_te, dtype=torch.float64)).numpy(), float(loss.item())


def n_parameters(in_dim, hidden, layers):
    return in_dim * hidden + hidden + layers * (hidden * hidden + hidden) + hidden + 1


# ------------------------------------------------------------------------------------- kind prior
def kind_prior(node_kind, train_targets):
    """K0_kind: candidate of kind k scores n_k / N_k (n_k training targets of kind k, N_k candidates of kind k)."""
    node_kind = np.asarray(node_kind)
    n = np.bincount(node_kind[np.asarray(train_targets, dtype=int)], minlength=3).astype(float)
    N = np.bincount(node_kind, minlength=3).astype(float)
    return n[node_kind] / N[node_kind]
