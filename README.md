# CHARGE — EV Charging Network Simulation

**Chaos-Hardened Adaptive Routing via Game Equilibrium**

Live portfolio demo for the CHARGE minor project — a distributed game-theoretic controller for EV charging networks, with real-time animated simulation.

🔗 **Live site:** [charge-ev.onrender.com](https://charge-ev.onrender.com)

---

## What It Shows

A 6-bus ring network with 5 EV charging stations reaches Nash equilibrium through a non-cooperative game, then survives a line fault at t = 400 s. You can watch it happen in real time and tune the system yourself.

**Interactive controls:**
- **κ slider (0–18)** — load-balancing correction strength; trades off ΔL vs I²R loss
- **Router toggle** — Simple (proportional) vs Dijkstra (impedance-aware)
- **Inject Fault** — opens line 6-1 mid-run; watch the network reroute
- **1× / 5× speed** and **Pause**

---

## The Physics

**Game payoff for station i:**

$$U_i = \alpha d_i - \frac{\beta}{N}\left[\max(0,\,\Sigma d - C)\right]^2 - \gamma(d_i - \bar{d})^2$$

Gradient ascent converges to Nash equilibrium: **Σd = 51 250 W** (10 250 W/station) in ~2.1 s.

**Key numbers:**

| Scenario | ΔL | I²R Loss | Saving |
|---|---|---|---|
| Simple router (baseline) | ~115 W | 2 877 W | — |
| Dijkstra κ = 0 | ~3 943 W | 2 546 W | **11.5 %** |
| Dijkstra κ = 2 | ~1 183 W | 2 773 W | **3.6 %** |
| Dijkstra κ = 5 | ~592 W | 2 828 W | **1.7 %** |

**Stability bound:** κ < 19.15 (pole a = 0.915 − 0.1κ, verified analytically and in simulation).

**Chaos:** Each node is perturbed by a logistic map (r = 3.9, λ ≈ +0.497) — the controller stabilises demand despite bounded chaos.

---

## Network Topology

```
      [0.05]
  T ──────── S1
  │  (transformer)  │
[0.15]           [0.90]
  │                 │
  S5 ──── S4     S2 ──── S3
  [0.10] [0.20] [0.15]
         ╲             ╱
          [0.25 chord]
```

Line T-S5 (R = 0.15 Ω) opens at t = 400 s.  
Post-fault ΣR: 1.30 Ω → 4.60 Ω (×3.54).

---

## Stack

| Layer | Tech |
|---|---|
| Simulation | Python 3.11, NumPy |
| Backend | FastAPI + WebSocket (uvicorn) |
| Frontend | Vanilla HTML5 Canvas — no frameworks |
| Hosting | Render.com (free tier) |

---

## Run Locally

```bash
pip install -r requirements.txt
uvicorn main:app --reload
# → http://localhost:8000
```

---

## Project Context

**Minor Project — B.Tech Electronics & Instrumentation**  
MIT Manipal · Aug – Nov 2026  
Guide: Dr. Chinmay Rajhans, Assistant Professor, School of Electrical Engineering

The MATLAB/Simulink model was developed and verified first; this Python simulation is an independent port that reproduces the core results within 0.1 W.
