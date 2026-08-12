# Indian Railways End-to-End Corridor Optimizer (IRECO)
## Autonomous Cognitive Simulation Engine
### Combining Numerical, Real-World, and Logical Data for Intelligent Section Control

---

## 1. System Philosophy & Executive Summary

The **IRECO Autonomous Cognitive Simulation Engine** operates as an intelligent real-time middleware brain designed to sit directly on top of Indian Railways' Control Office Application (COA). 

It continuously fuses three distinct data streams:
1. **Numerical Data**: Live ISRO RTIS GPS satellite telemetry, speeds, distances, headways, and acceleration profiles.
2. **Real-World Infrastructure Data**: OpenStreetMap (OSM) track geometry, loop siding lengths (750m), platform counts, and turnout speed restrictions.
3. **Logical G&SR Data**: General & Subsidized Rules (G&SR), precedence matrices, signal block constraints, and station master radio comms protocols.

The system adheres to a strict operational boundary: **It never alters the official master timetable.** Instead, it makes real-time tactical adjustments (loop holding, speed regulation, platform re-routing, and minor departure holds) strictly when necessary for overall network optimization, while providing an interactive negotiation workflow for the Section Controller (SCOR / Officer).

---

## 2. Core Operational Constraints & Boundaries

```
+-----------------------------------------------------------------------------------+
|                        STRICT OPERATIONAL BOUNDARY                                |
|                                                                                   |
|  [ MASTER TIMETABLE ]  -->  CANNOT BE MUTATED OR EDITED PERMANENTLY               |
|                             (Fixed Baseline Schedule Contract)                    |
|                                                                                   |
|  [ TACTICAL OPTIMIZER ]-->  PERMITTED TO MAKE MINOR TACTICAL ADJUSTMENTS ONLY:    |
|                             - Loop Line Holds & Overtakes                         |
|                             - Dynamic Coasting / Speed Advisories                 |
|                             - Station Dwell Time Compression                      |
|                             - Platform Re-Routing                                 |
|                             - Minor Departure Hold (for Overall Corridor Benefit) |
+-----------------------------------------------------------------------------------+
```

1. **Timetable Integrity**: The master published schedule is treated as an immutable baseline. The engine never modifies master schedules.
2. **Tactical-Only Interventions**: The engine only suggests micro-adjustments during live running to resolve active or predicted conflicts.
3. **Overall Network Benefit Criterion**: Any tactical departure hold or loop delay is evaluated against total corridor impact. A 3-minute hold on a Superfast train is only recommended if it saves >15 minutes of cascade delay for trailing premium trains or freight blocks.

---

## 3. Real-Time Multi-Modal Data Ingestion Engine

The engine is engineered to parse, harmonize, and understand any input across four layers:

```
                  +--------------------------------------------------+
                  |         MULTI-MODAL DATA INGESTION ENGINE        |
                  +--------------------------------------------------+
                                           |
         +-------------------+-------------+-------------+-------------------+
         |                   |                           |                   |
         v                   v                           v                   v
+-----------------+ +-----------------+         +-----------------+ +-----------------+
|  NUMERICAL DATA | |  REAL-WORLD GIS |         |   LOGICAL RULES | | REAL-TIME EVENTS|
|                 | |                 |         |                 | |                 |
| - ISRO RTIS GPS | | - OSM Geometry  |         | - G&SR Rulebook | | - Signal Defect |
| - Train Speeds  | | - Loop Siding   |         | - Priority      | | - OHE Wire Snap |
| - Accelerations | |   Lengths (750m)|         |   Weights (P12) | | - Winter Fog    |
| - Headways (3m) | | - Platforms     |         | - VHF Radio Comms| | - Track Washout |
+-----------------+ +-----------------+         +-----------------+ +-----------------+
```

---

## 4. Real-Time Logging & Station Master Comms Subsystem

Every event, state transition, conflict detection, optimization recommendation, and officer interaction is logged continuously in **real-time**:

1. **Console & System Log**: Streams live timestamped metrics, distance markers, speeds, and block section occupancies.
2. **Station Master VHF Comms Log (`simulation_comms_log.json`)**: Every line clear, loop assignment, or departure authorization is formatted into official G&SR radio syntax with Private Numbers (PN):
   * `[06:00] [NDLS SM -> GZB SM]: Train #22436 (Vande Bharat Express) departed on schedule. [PN-488]`
   * `[06:12] [ALJN SM -> SCOR CONTROL]: Train #58210 (BOXN Freight) routed to Loop 2 for precedence. [PN-912]`

---

## 5. Human-in-the-Loop Officer Negotiation Protocol

The engine respects the officer's authority while providing intelligent feedback:

```
                             OFFICER NEGOTIATION WORKFLOW
                             
                 +-------------------------------------------------+
                 |  Engine Detects Conflict & Generates Action #1  |
                 |  (Includes G&SR Action Rationale & Delay Saved) |
                 +------------------------+------------------------+
                                          |
                                          v
                         Is Decision Approved by Officer?
                                   /             \
                             YES  /               \  NO (Officer Proposes Action B)
                                 /                 \
                                v                   v
                   +------------------+   +-----------------------------------+
                   | Execute Action #1|   | Engine Evaluates Officer's Action |
                   | & Broadcast VHF  |   +-----------------+-----------------+
                   +------------------+                     |
                                                            v
                                            Is Officer's Action Safe & Viable?
                                                    /               \
                                              YES  /                 \  NO (Causes Cascade)
                                                  /                   \
                                                 v                     v
                                    +--------------------+   +--------------------+
                                    | Execute Officer's  |   | Engine Generates   |
                                    | Decision (Action B)|   | Counter-Proposal #2|
                                    +--------------------+   +---------+----------+
                                                                       |
                                                                       v
                                                        Does Officer Insist on Action B?
                                                                 /            \
                                                           YES  /              \ NO
                                                               /                \
                                                              v                  v
                                                  +------------------+   +---------------+
                                                  | Execute Action B |   | Execute       |
                                                  | & STORE IN DB    |   | Proposal #2   |
                                                  | (Learning & Audit|   +---------------+
                                                  +------------------+
```

### Step-by-Step Negotiation Rules:

1. **Step 1: Primary Engine Recommendation (#1)**
   * Engine detects a conflict 45 minutes ahead and generates an optimal recommendation with rationale:
   * E.g., *"Hold Freight #58210 at Aligarh Loop Line 2 for 11 mins to let Vande Bharat #22436 pass. Saves 52 mins total delay."*

2. **Step 2: Officer Rejection & Alternative Proposal**
   * If the officer disagrees, they input an alternate decision (e.g., *"Do not loop Freight #58210; let it run to Tundla"*).

3. **Step 3: Real-Time Engine Evaluation & Counter-Proposal (#2)**
   * The Engine immediately evaluates the officer's input on the live space-time graph:
   * **If Reasonable/Safe**: Engine accepts the officer's decision, executes it, and updates the COA graph.
   * **If Unfavorable/Causes Cascade**: Engine presents **Counter-Proposal #2** with explicit trade-off metrics:
     > *"WARNING: Allowing Freight #58210 to proceed will cause a 14-minute signal check on Vande Bharat #22436 at Tundla, resulting in 120 passenger-hours lost downstream. Counter-Proposal #2: Hold Freight at Somna station instead (saves 38 mins)."*

4. **Step 4: Insist & Database Persistence (`Officer_Feedback_and_Learning_DB`)**
   * If the officer **insists** on their decision, the engine **never deadlocks**; it immediately executes the officer's choice.
   * Simultaneously, it logs the entire interaction into the **`Officer_Feedback_and_Learning_DB`**:
     * Timestamp, Corridor State, Engine Recommendation #1, Officer Proposal, Engine Warning, Final Outcome, and Net Delay Impact.
   * **Purpose of DB**: Used for post-shift divisional audits and continuous Reinforcement Learning (RL) policy fine-tuning.

---

## 6. Database Schema for Officer Learning (`Officer_Feedback_and_Learning_DB`)

```json
{
  "event_id": "EVT_20260811_061245",
  "timestamp": "2026-08-11T06:12:45Z",
  "corridor_section": "ALJN-TDL",
  "live_trains_count": 14,
  "engine_recommendation": {
    "action": "LOOP_HOLD",
    "target_train": "58210",
    "location": "ALJN_LOOP_2",
    "duration_min": 11,
    "rationale": "Precedence yield for Vande Bharat #22436",
    "projected_corridor_delay_min": 12.5
  },
  "officer_input": {
    "action": "PROCEED_MAIN",
    "target_train": "58210",
    "reason_given": "Freight carrying urgent power-plant coal load"
  },
  "engine_evaluation": {
    "is_safe": true,
    "causes_cascade": true,
    "impact_warning": "Vande Bharat #22436 delayed by 14.2 min",
    "counter_proposal": "LOOP_HOLD_SOMNA"
  },
  "final_decision_source": "OFFICER_OVERRIDE_INSISTED",
  "actual_observed_corridor_delay_min": 26.8,
  "audit_flag": "HIGH_PASSENGER_IMPACT"
}
```

---

## 7. Summary Architecture Description

The **IRECO Autonomous Cognitive Simulation Engine** is a multi-modal, real-time decision support system. It ingests numerical GPS signals, physical GIS infrastructure data, and logical G&SR rulebooks to maintain an accurate digital twin of the railway corridor. 

Without altering master timetables, it optimizes live tactical movements, streams real-time logs and Station Master radio comms, and provides an interactive negotiation interface for Section Controllers—evaluating officer overrides in real time and learning from every human interaction via persistent database storage.
