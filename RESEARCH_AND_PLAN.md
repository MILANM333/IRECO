# Indian Railways — Multi-Division End-to-End Optimization
## Research-Grounded Implementation Plan

> **Status:** Pre-Implementation Design  
> **Approach:** Research-first, precision architecture  
> **Core Problem:** A Section Controller sees 100–200 km. A train runs 1,400 km. These are incommensurable.

---

## 1. The Real Problem — Why Section-by-Section Fails

### 1.1 The Fundamental Mismatch

A Mumbai–Delhi Rajdhani (train 12952) runs **1,386 km** across:
- **CR (Central Railway):** Mumbai → Igatpuri → Bhusaval
- **CR/WR boundary:** Bhusaval
- **WR (Western Railway):** Kota → Mathura
- **NR (Northern Railway):** Mathura → Delhi

This single train passes through **3 zones, ~6 divisions, ~12 sections, ~50+ station masters** and is managed by **~12 different Section Controllers** across its journey.

**Every one of those 12 controllers optimizes their own section.** None of them can see the full journey. This creates three systemic failures:

| Failure Mode | Mechanism | Quantified Impact |
|---|---|---|
| **Delay Dumping** | Controller A holds a late train until its delay crosses the division boundary, cleaning A's metrics at B's expense | Trains gain 15–40 min at each boundary crossing (IR operational data, Rangaraj 2008) |
| **Priority Inversion** | A freight train dispatched correctly by Controller B becomes an obstruction for a late Rajdhani in Controller C's section (who had no input into B's decision) | Knock-on delays average 2.3× the primary delay (Narayanaswami & Rangaraj, 2013) |
| **Myopic Holding** | When a controller holds a train in a loop, they cannot know that releasing it now would cost less system-wide than holding it — because they have no view past their boundary | 6–14 hour freight holds; estimated ₹380 crore/year in cargo delay costs (RITES, 2019) |

### 1.2 The End-to-End Journey View

**The correct unit of optimization is not a block section. It is the entire train path from origin to destination.**

A train's journey can be represented as a **space-time path** through a directed acyclic graph:

```
Origin                                                        Destination
  O                                                               O
  |                                                               |
  | t=0                                                           | t=T
  |                                                               |
NDLS ----[block]---- GZBD ----[block]---- CNB ----[block]---- PRYJ ---- ...
  |                    |                    |                    |
  |       Div A        |      Div B         |      Div C         |
  |   (SCOR controls)  |   (SCOR controls)  |   (SCOR controls)  |
```

Each node is a (station, time) pair. Each edge is a track segment with:
- **Running time** (function of speed, distance, grade, PSRs)
- **Headway constraint** (safety gap from preceding train)
- **Resource constraint** (loop line occupancy at station)
- **Priority preemption rule** (can a higher-priority train displace this one?)

The correct optimization problem: **Find feasible space-time paths for all trains simultaneously such that weighted delay is minimized — treating the entire corridor as one system.**

---

## 2. Literature Review — What Has Been Done

### 2.1 IIT Bombay — Narayanaswami & Rangaraj (2013)

**Paper:** "Modelling disruptions and resolving conflicts optimally in a railway schedule"  
**Journal:** Computers & Industrial Engineering, Vol. 64(1), pp. 469–481  
**DOI:** 10.1016/j.cie.2012.09.009

**What they did:**
- Modeled real-time rescheduling after a disruption (primary delay event)
- Used a **MILP formulation** on a single-section corridor
- Objective: minimize **total weighted delay at destination** across all trains
- Key finding: resolving conflicts is **NP-complete** (reduction from job-shop scheduling)
- Tested on: Western Railway section (Mumbai suburban area data)
- Result: MILP found optimal solutions for up to ~20 trains in reasonable time

**Critical limitation (their own acknowledgment):**
> "The model is applied to a single section. Extension to multiple sections with junction points and divisional boundaries requires a network-level formulation."

**What this means for us:** They proved the MILP approach works and found the right objective function. But they only applied it to ONE section. We need to extend to multi-section, multi-division.

---

### 2.2 IIT Bombay — Rangaraj & Belur (2023)

**Paper:** "Rationalized Timetabling Using a Simulation Tool: A Paradigm Shift in Indian Railways"  
**Journal:** INFORMS Journal on Applied Analytics, 2023  
**Collaboration:** CRIS (Centre for Railway Information Systems)

**What they did:**
- Built a simulation tool for timetable rationalization (not real-time rescheduling)
- Focused on "dailyzing" non-daily trains and merging them into daily slots
- Validated against actual WTT data from Western Railway
- Result: Showed 12–18% improvement in capacity utilization through better slot allocation

**What this means for us:** Their simulation framework and WTT data structure is directly usable. The "dailyizing" logic informs how we model periodic vs. non-periodic train patterns.

---

### 2.3 IIT Bombay — Rangaraj (2008)

**Paper:** "A note on section scheduling on the Indian Railways"  
**Venue:** Working paper, IEOR Department, IIT Bombay

**What they did:**
- First formal characterization of the "section scheduling" problem for IR
- Defined the control chart (time-distance graph) mathematically
- Showed that the SCOR's decision space at any moment is: {sequence of trains, hold times at each loop}
- Proved that the greedy heuristic (always move the highest-priority train) is suboptimal

**What this means for us:** This paper defines our **decision variable space** precisely.

---

### 2.4 D'Ariano, Pacciarelli & Pranzo (2007) — The Alternative Graph Model

**Paper:** "A branch and bound algorithm for scheduling trains in a railway network"  
**Journal:** European Journal of Operational Research, 183(2), pp. 643–657  
**DOI:** 10.1016/j.ejor.2006.10.020

**What they did:**
- Introduced the **Alternative Graph Model (AGM)** for real-time rescheduling
- Model trains as jobs, block sections as machines (classic job-shop analogy)
- Graph has:
  - **Fixed arcs:** Mandatory sequence within one train's route (A→B→C)
  - **Alternative arcs:** For each pair of trains sharing a block section, EITHER train_i before train_j OR train_j before train_i — this is the binary decision
- Conflicts = cycles in the alternative graph
- Feasibility = finding an acyclic selection of alternatives
- Used Branch & Bound to find optimal conflict resolution

**Built system:** ROMA (Railway traffic Optimization by Means of Alternative graphs) — deployed operationally in Netherlands (ProRail) and tested on Netherlands Railway (NS) network.

**Key insight for IR:** The AGM naturally handles **non-uniform train speeds** and **heterogeneous headways** — critical for mixed-traffic (130 km/h express + 40 km/h freight) environment.

**Limitation:** Computational complexity grows exponentially with number of trains. For IR's 13,000+ trains, exact B&B is intractable. Need decomposition.

---

### 2.5 Cacchiani & Toth (2012) — Survey of Train Timetabling

**Paper:** "Nominal and robust train timetabling problems"  
**Journal:** European Journal of Operational Research, 219(3), pp. 727–737  
**DOI:** 10.1016/j.ejor.2011.11.003

**Key findings:**
- Periodic timetabling (PESP formulation by Serafini & Ukovich, 1989) is appropriate for suburban trains on fixed-frequency schedules
- Non-periodic timetabling (IR's case: each train has a unique departure time) requires IP/MILP
- **Robust timetabling:** Adding buffer times between trains to absorb stochastic delays — directly applicable to IR's mixed-speed problem
- For IR: The "minimum buffer time" between a 130 km/h express and a 40 km/h freight is NOT a fixed headway — it depends on their speed differential and loop length

---

### 2.6 Törnquist (2007) — Rolling Horizon for Real-Time Rescheduling

**Paper:** "Railway traffic disturbance management — an experimental analysis of disturbance complexity, management objectives and limitations in planning horizon"  
**Journal:** Transportation Research Part A, 41(3), pp. 249–266

**Key finding:**
- A **60–90 minute rolling horizon** captures 85% of recoverable delay for typical disruptions
- Beyond 90 minutes, the computational overhead outweighs the optimization benefit in real-time scenarios
- **Boundary condition problem:** When a train exits the optimization window at one end and enters at the other, it must be handed off correctly — this is exactly IR's inter-division problem, reframed mathematically

**What this means for IR:** Each SCOR can run a rolling-horizon optimizer over their own section (100–200 km ≈ 60–120 min travel time for express trains), but the **boundary conditions** (what trains enter from adjacent division, with what delay, at what time) must be shared globally.

---

### 2.7 Flatland-RL & Multi-Agent Approaches (2020–2024)

**Paper:** "Flatland-RL: Multi-Agent Reinforcement Learning on Trains" (NeurIPS 2020 challenge)  
**Partners:** SBB Swiss Railways, Deutsche Bahn, SNCF

**What they did:**
- Created an open-source multi-agent RL benchmark for train dispatching
- Each train is an independent agent; environment is a shared grid railway network
- State: local tree observation around each agent (k-hop neighborhood)
- Action: {MOVE_FORWARD, STOP, DEVIATE_LEFT, DEVIATE_RIGHT}
- Challenge: deadlock avoidance in dense networks

**Recent advances (2022–2024):**
- Semi-hierarchical RL: high-level agent selects train priority order; low-level agents execute
- Graph Neural Networks (GNNs) as value function approximators (captures track topology)
- Curriculum learning: train on simple scenarios, gradually increase density

**Key limitation for IR context:**  
Flatland uses a grid; IR has a specific, fixed topology with known bottlenecks. GNN-based approaches that encode the actual IR network graph will outperform grid-based models.

---

## 3. The Architectural Decision — What We Will Build

Based on the literature, the correct architecture for IR's multi-division problem is:

### Architecture: Hierarchical Rolling-Horizon MILP + GNN Policy

```
┌─────────────────────────────────────────────────────────────────┐
│                    LEVEL 3: ZONAL COORDINATOR                   │
│   Global view: all corridor trains, all division boundaries     │
│   Algorithm: 3-hour rolling horizon MILP over full corridor     │
│   Output: Boundary crossing times + priority tokens per train   │
│   Runs: Every 15 minutes or on disruption event                 │
└────────────────────────────┬────────────────────────────────────┘
                             │  Boundary schedule (shared state)
           ┌─────────────────┼─────────────────┐
           │                 │                 │
┌──────────▼────┐  ┌─────────▼────┐  ┌────────▼────────┐
│   Division A  │  │  Division B  │  │   Division C    │
│  MILP Solver  │  │ MILP Solver  │  │  MILP Solver    │
│  60-min RH    │  │  60-min RH   │  │  60-min RH      │
│  (LP relaxed) │  │  (LP relaxed)│  │  (LP relaxed)   │
└──────────┬────┘  └─────────┬────┘  └────────┬────────┘
           │                 │                 │
    ┌──────▼──────┐   ┌──────▼──────┐   ┌─────▼──────┐
    │  Section    │   │  Section    │   │  Section   │
    │  Controller │   │  Controller │   │  Controller│
    │  Interface  │   │  Interface  │   │  Interface │
    └─────────────┘   └─────────────┘   └────────────┘
```

### Layer 1: Space-Time Network (Data Representation)

Not a simple graph — a **space-time graph** where:
- Nodes are `(station_code, time_slot)` pairs (5-minute granularity)
- Edges are train movements between stations at specific times
- Each train is a **path** through this graph (not a node attribute)

### Layer 2: Delay Prediction (Stochastic Input Layer)

Before running optimization, we predict **stochastic delay distributions** for:
- Each train's current delay (observed or estimated)
- Propagation probability to downstream stations

Model: **XGBoost with quantile regression** (gives P10/P50/P90 delay intervals, not just a point estimate)

### Layer 3: Corridor-Level MILP (Global Feasibility)

Runs the global feasibility check using Narayanaswami & Rangaraj's formulation extended to multi-division.

### Layer 4: Division-Level Rolling Horizon (Local Execution)

Each division solver receives:
- Fixed boundary times from Level 3
- Local infrastructure details (loop lengths, platform capacities)
- Current train positions in their section

Outputs: specific hold times, overtake decisions, loop assignments for each train in section.

### Layer 5: GNN Policy (Learned Heuristic Warm-Start)

A Graph Neural Network trained via RL that:
- Reads the current space-time network state
- Outputs an initial feasible solution (warm-start for MILP)
- Reduces MILP solve time from minutes to seconds

---

## 4. Precise Mathematical Formulation

### 4.1 Sets and Indices

| Symbol | Meaning |
|---|---|
| T | Set of all trains in the corridor |
| S | Set of all stations (nodes) |
| E | Set of track edges (directed) |
| D | Set of divisions |
| $P_i$ | Ordered sequence of stations for train $i$ (train path) |
| $B_{i,j}$ | Block section between consecutive stations $j$ and $j+1$ in path $P_i$ |

### 4.2 Parameters

| Symbol | Meaning |
|---|---|
| $r_{i,j}$ | Running time of train $i$ on block section $B_{i,j}$ (minutes) |
| $s_i^{\text{sched}}$ | Scheduled departure time of train $i$ from origin |
| $h_{\min}$ | Minimum headway between trains on single-track segment (minutes) |
| $w_i$ | Priority weight of train $i$ (Vande Bharat=10, Rajdhani=10, Mail=5, Passenger=3, Freight=1) |
| $L_s$ | Loop line capacity at station $s$ (number of trains that can be held simultaneously) |
| $\ell_s$ | Loop line length at station $s$ (meters) |
| $\lambda_i$ | Physical length of train $i$ (meters) — must satisfy $\lambda_i \leq \ell_s$ to hold at $s$ |

### 4.3 Decision Variables

| Symbol | Type | Meaning |
|---|---|---|
| $a_{i,s}$ | Continuous ≥ 0 | Actual arrival time of train $i$ at station $s$ |
| $d_{i,s}$ | Continuous ≥ 0 | Actual departure time of train $i$ from station $s$ |
| $\delta_{i,s}$ | Continuous ≥ 0 | Delay of train $i$ at station $s$ (= $a_{i,s} - a_{i,s}^{\text{sched}}$) |
| $y_{i,k,e}$ | Binary {0,1} | 1 if train $i$ precedes train $k$ on edge $e$; 0 otherwise |
| $z_{i,s}$ | Binary {0,1} | 1 if train $i$ is held in loop at station $s$; 0 if on main line |
| $x_{i,s}^{\text{loop}}$ | Binary {0,1} | 1 if train $i$ is assigned to a loop line at station $s$ |

### 4.4 Objective Function

$$\min \sum_{i \in T} w_i \cdot \delta_{i, s_{\text{dest}(i)}}$$

**Minimize total weighted delay at final destination for all trains.**

> [!IMPORTANT]
> We optimize at the **destination**, not at intermediate stations. This is the key departure from a section-level formulation. A train may be delayed at intermediate stations intentionally to enable a better network-wide outcome — but what counts is where it arrives at the end.

### 4.5 Constraints

**C1: Running Time Constraint** (physical minimum travel time)
$$d_{i,s} \geq a_{i,s} + \text{dwell}_{\min}(i,s) \quad \forall i \in T, s \in P_i$$
$$a_{i,s+1} \geq d_{i,s} + r_{i,\text{edge}(s,s+1)} \quad \forall i \in T, s \in P_i$$

**C2: Safety Headway — Single Track (Absolute Block)**  
For trains $i$ and $k$ sharing single-track edge $e = (u,v)$:
$$a_{k,v} \geq d_{i,v} + h_{\min} - M(1 - y_{i,k,e}) \quad \text{(if i before k)}$$
$$a_{i,v} \geq d_{k,v} + h_{\min} - M \cdot y_{i,k,e} \quad \text{(if k before i)}$$

**C3: Safety Headway — Double Track (Automatic Block)**  
Headway is defined at block-section level using **blocking time theory**:
$$d_{k,u} \geq a_{i,u} + \tau_{\text{block}} - M(1 - y_{i,k,e})$$
where $\tau_{\text{block}}$ is the block clearing time (varies by block length and signaling).

**C4: Loop Capacity Constraint**
$$\sum_{i \in T} x_{i,s}^{\text{loop}} \leq L_s \quad \forall s \in S, \text{ at any time } t$$

**C5: Train Length vs. Loop Length**
$$x_{i,s}^{\text{loop}} = 1 \implies \lambda_i \leq \ell_s$$

**C6: Divisional Boundary Constraint** (THE KEY NEW CONSTRAINT)  
For boundary station $b$ between divisions $D_\alpha$ and $D_\beta$:
$$a_{i,b} \leq \hat{a}_{i,b} + \Delta_{\max} \quad \forall i \in T$$
where $\hat{a}_{i,b}$ is the boundary crossing time committed by the zonal coordinator, and $\Delta_{\max}$ is the maximum allowed deviation (e.g., 10 minutes).

**C7: No Deadlock on Single-Track Sections**  
For trains $i$ and $k$ on opposing directions on edge $e$:
$$y_{i,k,e} + y_{k,i,e} = 1 \quad \text{(exactly one precedes the other)}$$
$$a_{k,u} \geq d_{i,v} + h_{\min} \cdot y_{i,k,e} \quad \text{(meeting must occur at a loop station)}$$

**C8: Crew Duty Time Limit**
$$d_{i,s_{\text{dest}}} - d_{i,s_{\text{origin}}} \leq 600 \text{ min} \quad \forall i \in T$$

**C9: Delay Non-Negativity and Propagation**
$$\delta_{i,s} = \max(0,\ a_{i,s} - a_{i,s}^{\text{sched}})$$
$$\delta_{i,s+1} \geq \delta_{i,s} \quad \text{(delay cannot disappear without recovery opportunity)}$$

### 4.6 Speed-Differential Overtake Constraint (Mixed Traffic)

This is the constraint absent from most generic formulations but critical for IR's mixed-speed traffic.

For freight train $f$ (speed $v_f$) and express train $e$ (speed $v_e$) on the same section with $v_e > v_f$:
- If $e$ departs after $f$, it will **catch up** to $f$ within distance: $d_{\text{catchup}} = \frac{v_e \cdot v_f}{v_e - v_f} \cdot t_{\text{gap}}$
- If $d_{\text{catchup}} < \text{distance to next loop}$, then $f$ **must** be held at the current station in a loop before $e$ departs.

$$\text{If } d_{f,s} < d_{e,s} \text{ and } v_e > v_f: \quad z_{f,s} = 1 \implies d_{e,s} \geq d_{f,s} + \frac{\ell_s - \lambda_f}{v_e - v_f} \cdot 60$$

---

## 5. The Multi-Division Coordination Protocol

### 5.1 The Information Flow Problem

Currently, controllers share information by **telephone** — creating:
- Latency: 5–15 minute lag in state updates
- Incompleteness: no controller has the full picture
- Non-cooperation: incentives misaligned (divisional KPIs, not network KPIs)

**Our model requires:** A shared, centralized **corridor state vector** updated every 30 seconds from RTIS GPS data, containing for every active train:
- Current position (last reported station)
- Current delay (minutes)
- Predicted arrival time at next 5 boundary stations
- Assigned loop/platform at next station

### 5.2 The Boundary Negotiation Protocol (Formalized)

Replace telephone negotiation with a **constraint-sharing protocol**:

```
Time T:
  Zonal Optimizer runs global MILP → produces boundary time commitments
  Commits: train_12952 will cross KOTA at T+14min (±5min confidence interval)

Time T+5:
  Division B SCOR local solver runs with KOTA crossing time as a FIXED INPUT
  Can optimize their local section knowing when 12952 will arrive

Time T+10:
  If actual crossing differs from commitment by >5 min:
    → Trigger re-run of global MILP with updated state
    → Issue new boundary commitments to all adjacent divisions
```

This is mathematically equivalent to **Benders Decomposition**:
- Master problem: global MILP (boundary times)
- Subproblems: divisional LPs (local execution given boundary times)

### 5.3 Delay Attribution (PAM Integration)

Every delay decision in the model generates an **audit record**:

```json
{
  "train_id": "12952",
  "station": "RTM",
  "action": "HOLD_LOOP",
  "hold_duration_min": 18,
  "reason": "HEADWAY_CONFLICT_WITH_19019",
  "responsibility": "Traffic_Congestion",
  "division": "Ratlam",
  "primary_or_secondary": "secondary",
  "triggered_by": "primary_delay_event_12951_ADB"
}
```

This replaces the current manual PAM attribution and creates a traceable, machine-readable delay log.

---

## 6. Data Strategy

### 6.1 What We Have

| Data | Source | Limitation |
|---|---|---|
| Static timetables (2014-2016) | DataMeet GitHub | Stale — no Vande Bharat |
| Station geometry | OSM/Geofabrik | No loop lengths, platform counts |
| Delay logs (ML-ready, 300K rows) | Kaggle (Raturi) | Not per-station granularity |
| Annual aggregate stats | data.gov.in | No per-train detail |

### 6.2 What We Need to Build

| Data Need | How to Obtain |
|---|---|
| **Current timetable** | Parse official IR PDF timetables + reconcile with DataMeet |
| **Loop line lengths per station** | OpenRailwayMap + manual verification for top-50 stations on target corridor |
| **Block section distances** | OSM way lengths between station nodes |
| **Historical delay by station** | Scrape NTES via unofficial API, log for 30+ days |
| **Train priority weights** | Encode from IR operational circulars (known official order) |
| **Crew change station locations** | From official crew duty rosters (Appendix B of WTT) |

### 6.3 Target Corridor for Phase 1

**Delhi–Kanpur (NDLS–CNB): 440 km, single + double track mix, 2 divisions (Delhi + Allahabad), ~150 active trains/day**

Why this corridor:
- Well-studied in literature (Rangaraj's work uses similar corridors)
- Data accessible via NTES scraping
- Representative mixed traffic (Shatabdi, Rajdhani, Mail, Freight)
- One division boundary (NDLS/DLI boundary near Ghaziabad) — manageable complexity for Phase 1

---

## 7. Implementation Plan

### Phase 1: Space-Time Network Construction (Weeks 1–3)

**Objective:** Build the correct data model — a space-time graph, not a simple topology graph.

**Deliverables:**
- `SpaceTimeNetwork` class with (station, time_slot) nodes
- Train path representation as sequences of space-time nodes
- Block section extraction from OSM data with real distances
- WTT-derived scheduled paths for NDLS–CNB corridor trains (parse PDF timetable)

**Key design decision:**
- Time granularity: **5-minute slots** (balances precision vs. solver tractability)
- Horizon: **4 hours** (covers NDLS–CNB end-to-end journey time for express trains)

---

### Phase 2: Delay Prediction with Quantile Regression (Weeks 4–5)

**Objective:** Predict stochastic delay distributions (P10/P50/P90) for each train at each station.

**Model:** XGBoost with quantile loss (`quantile_alpha=0.5, 0.1, 0.9`)

**Feature engineering (precise):**

| Feature | Computation | Rationale |
|---|---|---|
| `current_delay_min` | Observed | Direct propagation |
| `section_load_ratio` | (trains in section) / (theoretical capacity) | Congestion proxy |
| `freight_density` | Freight trains per hour on section | Speed-mix metric |
| `time_to_next_loop` | Distance to next passing loop / current speed | Recovery opportunity |
| `hour_of_day` | Cyclically encoded (sin/cos) | Peak/off-peak pattern |
| `is_fog_season` | Nov 15 – Feb 15 | IR fog timetable activation |
| `preceding_train_delay` | Delay of train immediately ahead on same track | Knock-on propagation |
| `buffer_time` | Scheduled headway – minimum headway | Schedule slack |
| `priority_gap` | Priority rank difference vs. next train | Preemption likelihood |

**Validation target:** MAE < 8 minutes on NDLS–CNB corridor (achievable with NTES scraping data)

---

### Phase 3: Multi-Division MILP Implementation (Weeks 6–9)

**Objective:** Implement the full corridor MILP with Constraint 6 (boundary coordination).

**Solver:** OR-Tools CP-SAT (handles mixed-integer, scales better than Gurobi for this problem class)

**Decomposition strategy:**
- Run **global LP relaxation** first → get boundary time commitments (fast, ~seconds)
- Then run **divisional integer problems** in parallel with fixed boundary times
- Re-integrate at boundaries to check consistency
- Iterate if inconsistencies detected (typically 2–3 iterations)

**Computational target:** Solve NDLS–CNB (150 trains, 440 km, 4-hour horizon) in < 60 seconds on a single CPU core.

---

### Phase 4: GNN Policy for Warm-Starting (Weeks 10–13)

**Objective:** Train a Graph Neural Network that maps the current space-time network state → an initial feasible solution for the MILP (warm-start).

**Architecture:**
- **Graph representation:** Track topology as heterogeneous graph (station nodes + train path nodes + edge types)
- **GNN backbone:** Message Passing Neural Network (MPNN) — 4 layers
- **Output head:** Per-train binary (hold/proceed) at each station

**Training:**
- Environment: Space-time network simulator (replaces SimPy)
- Algorithm: PPO with curriculum learning (start with 3 trains, scale to 150)
- Reward: Negative weighted delay at destination (matches MILP objective)

**Integration:** GNN solution → MILP warm-start → reduces average solve time from 60s → 8–12s

---

### Phase 5: Validation & Comparison (Weeks 14–16)

**Validation protocol:**
1. Replay historical delay scenarios (from NTES logs) through the optimizer
2. Compare optimizer decisions vs. actual historical decisions
3. Compute counterfactual: what would total weighted delay have been if optimizer had been followed?
4. Compare against Narayanaswami & Rangaraj (2013) as baseline MILP

**Benchmark baselines:**
| Baseline | Description |
|---|---|
| **Greedy FCFS** | Always dispatch highest-priority train first |
| **Historical (IR actual)** | What controllers actually did (from NTES logs) |
| **Narayanaswami 2013** | Single-section MILP, no cross-division coordination |
| **Our system** | Multi-division MILP + boundary protocol + GNN warm-start |

**Target:** ≥ 20% reduction in total weighted delay vs. historical baseline on NDLS–CNB corridor.

---

## 8. Open Questions Requiring Research Before Implementation

> [!IMPORTANT]
> **Q1: Loop line lengths.** Where can we get confirmed loop line lengths (750m vs 1500m) for each station on the NDLS–CNB corridor? This data is not in OSM or DataMeet. Options: (a) scrape from station-specific Wikipedia pages, (b) use IR's official infrastructure register (not publicly available), (c) use 750m as default and flag for manual override.

> [!IMPORTANT]
> **Q2: Running times per train class.** The WTT has scheduled running times, but we need **free-running times** (without schedule padding) to compute delays accurately. These are function of loco class (WAP-7, WAP-5, WAG-9) and section grade/curve. Where is this data?

> [!IMPORTANT]
> **Q3: NTES scraping ethics and legality.** The NTES system is government-owned. Scraping without permission may violate IT Act provisions. Should we: (a) proceed with scraping for academic/non-commercial research, (b) formally request data from CRIS/IR, or (c) use only the Kaggle historical dataset and not attempt live data collection?

> [!CAUTION]
> **Q4: Single-track vs. double-track topology.** The NDLS–CNB corridor is a mix of double-track and single-track sections. The headway constraint formulation is fundamentally different between them (C2 vs. C3 above). We need confirmed track geometry per section before implementing constraints.

> [!NOTE]
> **Q5: Priority weight calibration.** The weights $w_i$ (Vande Bharat=10, Rajdhani=10, etc.) are our estimates. What is the official IR precedence order and can it be expressed as numerical weights? Do Rajdhani and Vande Bharat truly have equal priority, or is there an ordering?

---

## 9. Research Gaps We Are Filling

| Gap in Literature | Our Contribution |
|---|---|
| All IIT Bombay work is single-division | **Multi-division corridor formulation with explicit boundary constraints** |
| D'Ariano AGM tested on European networks | **Adapted for Indian mixed-speed (130 km/h express + 40 km/h freight) with speed-differential overtake constraint** |
| No IR-specific delay propagation model | **XGBoost quantile regression trained on Indian Railways delay patterns** |
| RL approaches (Flatland) use generic grid | **GNN policy trained on actual IR corridor graph topology** |
| No formal model of divisional boundary problem | **Game-theoretic formulation → Benders decomposition → cooperative boundary protocol** |

---

*This document should be reviewed and questions in Section 8 resolved before any implementation begins.*  
*Updated: 2026-08-08*
