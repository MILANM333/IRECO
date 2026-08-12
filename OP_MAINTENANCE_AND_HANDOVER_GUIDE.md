# Indian Railways End-to-End Corridor Optimizer (IRECO)
## Operational Maintenance (Blocks) & Divisional Handover Refusal Guide

This guide describes how IRECO programmatically handles **track maintenance windows**, **overhead equipment (OHE) de-energization (power blocks)**, and **inter-divisional handover refusals (Line Clear Refusals)**. 

---

## 1. TRACTION TIME & TRACK MAINTENANCE (BLOCKS)

In Indian Railways, maintenance is not done on the fly; it requires formal, scheduled closures called **Blocks**.

```
                   [ 25 kV AC OHE POWER BLOCK ]
  =================== (De-energized Wire) ===================
          x                                            x
  ----------------- (Electric Loco: Stopped) -----------------
  
  ----------------- (Diesel Loco: Can Proceed) ---------------
```

### 1.1 Key Terminology
*   **Power Block:** The de-energization of the Overhead Equipment (OHE) carrying 25 kV AC current. Electric locomotives (e.g. `WAP-7` passenger, `WAG-9` freight) cannot operate. Diesel locomotives (e.g. `WDM-3D`) can still pass if permitted.
*   **Traffic Block (Line Block):** Complete closure of a track segment to all rolling stock. No train (electric or diesel) may enter.
*   **Traction Power Controller (TPC):** The controller who cuts the power supply in coordination with the Section Controller.
*   **Line Clear Collars:** Physical/digital locks placed on signal consoles to prevent a Station Master from accidentally pulling a lever to route a train into a dead section.

---

### 1.2 Mathematical Formulation in MILP

To model this, we define a **Maintenance Block** as an interval of time on block section $e = (u,v)$ from $T_{\text{start}}$ to $T_{\text{end}}$.

#### A. Traffic Block (Absolute Track Closure)
No train can occupy block section $e$ during the maintenance window.
*   **Math Constraint:**
    For every train $i$ traversing block section $e$ between stations $u$ and $v$:
    $$\text{Either } d_{i,u} \geq T_{\text{end}} \quad \text{OR} \quad a_{i,v} \leq T_{\text{start}}$$
*   **Symbol Breakdown:**
    *   **$d_{i,u}$:** Departure time of train $i$ from station $u$ (entering the block).
    *   **$a_{i,v}$:** Arrival time of train $i$ at station $v$ (exiting the block).
    *   **$T_{\text{start}}$ and $T_{\text{end}}$:** Start and end times of the track maintenance block.
*   **Technical Explanation:**
    This is a disjunction (an OR constraint). In OR-Tools CP-SAT, we implement this using **Interval Variables**. We define a fixed interval for the maintenance block `model.NewIntervalVar(T_start, T_end - T_start, T_end, 'maint_block')` and a traversal interval for each train `model.NewIntervalVar(dep[i][u], run_time, arr[i][v], 'train_interval')`. We then enforce:
    `model.AddNoOverlap([train_interval, maint_block])`
*   **Non-Technical Explanation:**
    You cannot have workers painting the track while a train is running on it. The train must either completely cross the section before the workers start, or wait at the station until the workers pack up and leave.

#### B. Power Block (OHE Traction De-energization)
Only electric trains are stopped. Diesel trains can pass.
*   **Math Constraint:**
    Let $\text{IsElectric}(i) \in \{0, 1\}$ be a parameter that is $1$ if train $i$'s locomotive is electric (e.g. `WAP7`, `WAG9`) and $0$ if diesel (e.g. `WDM3`).
    $$\text{IsElectric}(i) = 1 \implies (d_{i,u} \geq T_{\text{end}} \quad \text{OR} \quad a_{i,v} \leq T_{\text{start}})$$
*   **Technical Explanation:**
    The solver applies the `NoOverlap` constraint conditionally based on the train's traction type:
    ```python
    if train.loco_class.startswith(('WAP', 'WAG')):
        model.AddNoOverlap([train_interval, power_block])
    ```
*   **Non-Technical Explanation:**
    If the overhead electricity is turned off, electric trains have no power and will get stuck. Diesel trains, which generate their own power using fuel, can roll right through the dead zone. The computer checks the engine class; if it runs on wire electricity, it locks it out of the dead section.

---

## 2. DIVISION OFFICE HANDOVER & REFUSAL (LINE CLEAR REFUSAL)

When a train moves from the Delhi Division (NR) to the Prayagraj Division (NCR), the transition point is Ghaziabad (`GZB`). Sometimes, Division B cannot accept the train.

```
       [ DIVISION A ]                      [ DIVISION B ]
  (Delhi Control Office)             (Prayagraj Control Office)
            |                                    |
            +------------ [ GZB Boundary ] <-----+
                         (Interchange Node)
                         
   If Division B is congested:
   SM B Refuses "Line Clear" -> Exchanges Private Number -> Train Held in Div A
```

### 2.1 Key Operational Protocol
*   **Line Clear:** Before a Station Master (SM) can signal a train to leave, they must ask the SM of the next station for "Line Clear".
*   **Handover Refusal (Line Clear Refusal):** If Division B is congested (e.g. Tundla yard is full), the Station Master at the boundary station in Division B will refuse to grant "Line Clear" to the incoming train from Division A.
*   **Private Numbers (Security Tokens):** In real life, Station Masters do not just say "no" over the phone. To prevent disputes and log accountability, the SM of Division B must generate a unique numeric token called a **Private Number (PN)** (e.g. `PN-47`) and dictate it to the SM of Division A. This PN is written in the Train Signal Register (TSR) to officially log the refusal.

---

### 2.2 Mathematical Representation in the Optimization Protocol

In our hierarchical model, a handover refusal is represented as a **Boundary Availability Window** at the proxy node $b$ (e.g., Ghaziabad).

#### A. Modeling Refusal Windows (Temporal Blockout)
If Division B refuses to accept trains between $T_{\text{refuse\_start}}$ and $T_{\text{refuse\_end}}$:
*   **Math Constraint:**
    For any train $i$ trying to enter the boundary station $b$:
    $$a_{i,b} \geq T_{\text{refuse\_end}}$$
    *(Assuming the train must be held back in Division A).*
*   **Technical Explanation:**
    The Zonal Coordinator updates the boundary availability vector. The arrival variable $a_{i,b}$ for any train crossing the boundary is restricted from taking values in the refusal interval:
    `model.Add(arr[i][b] >= refuse_end).OnlyEnforceIf(refusal_active)`
    This forces the local Division A solver to hold the train at local loops (like Aligarh or Khurja) before it reaches the boundary.

*   **Non-Technical Explanation:**
    If the border gate (Ghaziabad) is closed until 10:00 AM, the train cannot cross the border at 9:30 AM. The optimizer recognizes this border closure and automatically stops the train at an earlier station loop where there is space, rather than letting it sit on the main track and block the border gate.

---

## 3. PITCHING & DEFENDING OPERATION BLOCKS TO HACKATHON JUDGES

### Q1: "How does your model represent real-world safety procedures during traction power blocks?"
*   **Defense:**
    > "Safety procedures are modeled using **conditional disjunctive intervals** in our CP-SAT solver. When a Traction Power Block is active, the Traction Power Controller (TPC) de-energizes the OHE line. Our model reflects this by checking the locomotive class of each train. If a train is electric (e.g. `WAP-7`), the solver generates a `NoOverlap` constraint between that train's track traversal interval and the de-energized time window. This mathematically guarantees that no electric train is scheduled to enter a dead section, while allowing diesel-hauled trains to bypass the restriction if track maintenance (a Traffic Block) is not simultaneously active."

### Q2: "Divisions are run by different offices who often blame each other for delays. How does your model resolve disputes over handover refusals?"
*   **Defense:**
    > "We replace manual phone disputes with a **machine-readable Private Number exchange protocol** in our data layer. When a receiving station refuses 'Line Clear', a formal refusal token (representing the real-world Private Number) is logged with a timestamp in the database. In the optimization layer, this token translates to a hard lower bound on the boundary arrival variable ($a_{i, \text{boundary}} \geq T_{\text{refusal\_end}}$) for the giving division. This provides clear, audited accountability in our delay logs (PAM-compatible), showing exactly which division initiated the hold and why, eliminating the 'delay dumping' blame game."
