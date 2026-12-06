"""
CHARGE Simulation Engine
Chaos-Hardened Adaptive Routing via Game Equilibrium for EV Charging Networks
Aniket Biswas | MIT Manipal | 2026

Ported from MATLAB/Simulink model. Verified against MATLAB output:
  Nash equilibrium: 51,250 W (10,250 W per station)
  Simple router post-fault ΔL: ~114.7 W
  Dijkstra κ=0 post-fault loss saving: ~11.5%
"""

import numpy as np

# ── Network topology ──────────────────────────────────────────────────────────
# 6-bus ring with one chord.
# MATLAB buses 1–6 → Python 0-index: transformer at bus 0 (MATLAB bus 1),
# stations S1–S5 at buses 1–5 (MATLAB buses 2–6).
# Edges: (u, v, R)
EDGES_NORMAL = [
    (0, 1, 0.05),   # 1-2
    (1, 2, 0.90),   # 2-3
    (2, 3, 0.15),   # 3-4
    (3, 4, 0.20),   # 4-5
    (4, 5, 0.10),   # 5-6
    (5, 0, 0.15),   # 6-1  ← opens at fault
    (2, 5, 0.25),   # 3-6 chord
]
EDGES_FAULT = [e for e in EDGES_NORMAL if not (
    (e[0] == 5 and e[1] == 0) or (e[0] == 0 and e[1] == 5)
)]

# Transformer at bus 0 (MATLAB bus 1); stations S1–S5 at buses 1–5
TRANSFORMER_BUS = 0
STATION_BUSES   = [1, 2, 3, 4, 5]   # Python bus indices for S1–S5
N_STATIONS = 5

# ── Game constants ────────────────────────────────────────────────────────────
ALPHA  = 1.0        # reward per watt
BETA   = 0.002      # overload penalty coefficient
GAMMA  = 0.001      # fairness penalty coefficient
ETA    = 300.0      # gradient step size
C      = 50_000.0   # feeder capacity (W)
D_MIN  = 500.0      # min demand per station (W)
D_MAX  = 15_000.0   # max demand per station (W)

# ── Node constants ────────────────────────────────────────────────────────────
DT     = 0.1        # timestep (s)
RHO    = 0.85       # load decay
G_DIST = 2000.0     # chaos gain (W)
ALPHA_T= 4e-5       # thermal gain
ETA_T  = 0.02       # cooling rate
T_AMB  = 30.0       # ambient temperature (°C)
V_BUS  = 400.0      # fixed bus voltage (V)

# ── Chaos (logistic map) ─────────────────────────────────────────────────────
R_CHAOS = 3.9

# ── Routing ───────────────────────────────────────────────────────────────────
K_R = 0.3           # Dijkstra efficiency sensitivity


def dijkstra(edges, source, n_buses=6):
    """Shortest-path resistance from source to all buses."""
    INF = float('inf')
    dist = [INF] * n_buses
    dist[source] = 0.0
    visited = [False] * n_buses
    # adjacency
    adj = {i: [] for i in range(n_buses)}
    for u, v, r in edges:
        adj[u].append((v, r))
        adj[v].append((u, r))
    for _ in range(n_buses):
        # pick unvisited with min dist
        u = min((i for i in range(n_buses) if not visited[i]), key=lambda i: dist[i])
        if dist[u] == INF:
            break
        visited[u] = True
        for v, r in adj[u]:
            if dist[u] + r < dist[v]:
                dist[v] = dist[u] + r
    return dist


class CHARGESimulation:
    def __init__(self, kappa=2.0, router='dijkstra', fault_time=400.0):
        self.kappa      = kappa
        self.router     = router        # 'simple' or 'dijkstra'
        self.fault_time = fault_time

        # state
        self.t   = 0.0
        self.d   = np.full(N_STATIONS, C / N_STATIONS)   # demands (W)
        self.L   = np.full(N_STATIONS, C / N_STATIONS)   # loads (W)
        self.T   = np.full(N_STATIONS, T_AMB + 20.0)     # temperatures (°C)
        self.D   = np.full(N_STATIONS, C / N_STATIONS)   # smoothed demand

        # chaos seeds (one per station)
        self._cx = np.array([0.1, 0.3, 0.5, 0.7, 0.9])  # seed=7 spread

        # pre-compute path resistances
        self._R_normal = self._compute_R(EDGES_NORMAL)
        self._R_fault  = self._compute_R(EDGES_FAULT)

        self.faulted = False

    def _compute_R(self, edges):
        dist = dijkstra(edges, TRANSFORMER_BUS)
        return np.array([dist[i] for i in STATION_BUSES])

    def _chaos_step(self):
        """Advance logistic map for each station, return disturbance (W)."""
        self._cx = R_CHAOS * self._cx * (1 - self._cx)
        return G_DIST * (self._cx - 0.5)   # zero-mean ±1 kW

    def _path_R(self):
        return self._R_fault if self.faulted else self._R_normal

    def _game_step(self):
        """Gradient update for all stations."""
        total_d = np.sum(self.d)
        d_bar   = np.mean(self.d)
        excess  = max(0.0, total_d - C)

        grad = (ALPHA
                - (2 * BETA / N_STATIONS) * excess
                - 2 * GAMMA * (self.d - d_bar))

        # thermal throttle
        theta = np.clip((self.T - 45.0) / 20.0, 0.0, 0.9)

        self.d = np.clip(self.d + ETA * (1 - theta) * grad, D_MIN, D_MAX)

    def _route(self):
        """Convert demands to delivered power (W).

        Dijkstra router: allocates the total feeder budget proportionally
        to station efficiency (eff_i = 1/(1+k_R·R_i)), so low-impedance
        stations receive more power. This is a proportional reallocation of
        the total budget min(Σd, C), not a per-station scaling.

        Simple router: each station gets its demand d_i (equal share when
        all demands are equal at Nash equilibrium).

        Both then apply the κ load-balancing correction: u_i += κ(L̄ − L_i).
        """
        R = self._path_R()
        total_budget = min(float(np.sum(self.d)), C)

        if self.router == 'dijkstra':
            eff = 1.0 / (1.0 + K_R * R)
            shares = eff / np.sum(eff)
            raw = total_budget * shares
        else:
            # Simple: proportional to demand (equal at Nash)
            raw = self.d * (total_budget / np.sum(self.d))

        # κ load-balancing correction
        L_bar = np.mean(self.L)
        u = raw + self.kappa * (L_bar - self.L)
        return np.clip(u, 0.0, D_MAX)

    def _node_step(self, u, disturbance):
        """Advance node states."""
        self.L = self.L + DT * (u - RHO * self.L + disturbance)
        self.T = self.T + DT * (ALPHA_T * u - ETA_T * (self.T - T_AMB))
        self.D = 0.9 * self.D + 0.1 * u

    def _loss(self, u):
        R = self._path_R()
        I = u / V_BUS
        return float(np.sum(I**2 * R))

    def step(self):
        """Advance simulation by one timestep. Returns state dict."""
        self.t += DT

        # fault
        if self.t >= self.fault_time and not self.faulted:
            self.faulted = True

        # game
        self._game_step()

        # route
        u = self._route()

        # chaos
        dist = self._chaos_step()

        # nodes
        self._node_step(u, dist)

        # metrics
        dL   = float(np.max(self.L) - np.min(self.L))
        loss = self._loss(u)
        nash_err = float(np.linalg.norm(
            np.abs(np.sum(self.d) - C) / N_STATIONS * np.ones(N_STATIONS)
        ))

        return {
            't':          round(self.t, 1),
            'faulted':    self.faulted,
            'demands':    self.d.tolist(),
            'loads':      self.L.tolist(),
            'temps':      self.T.tolist(),
            'delivered':  u.tolist(),
            'total_load': float(np.sum(self.L)),
            'dL':         dL,
            'loss':       loss,
            'nash_err':   nash_err,
            'kappa':      self.kappa,
            'router':     self.router,
            'R':          self._path_R().tolist(),
        }

    def reset(self, kappa=None, router=None):
        """Reset simulation with optional new parameters."""
        k = kappa if kappa is not None else self.kappa
        r = router if router is not None else self.router
        self.__init__(kappa=k, router=r, fault_time=self.fault_time)
