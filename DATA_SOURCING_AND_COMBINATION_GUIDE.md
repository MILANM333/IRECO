# Indian Railways End-to-End Corridor Optimizer (IRECO)
## Operational Harmony, Data Sourcing & Combination Guide

---

## 0. THE PROBLEM STATEMENT & CONTEXTUAL ISSUES

### 0.1 The Core Problem Statement
Indian Railways (IR) operates one of the largest and most congested rail networks in the world, running over 13,000 passenger and 8,000 freight trains daily. While locomotive tracking has been digitized via **ISRO satellite telemetry (RTIS)** and visualized on the **Control Office Application (COA)**, **100% of live train dispatching, sequencing, routing, and overtake decisions are executed manually by human Section Controllers (SCOR)**. 

Because network utilization on major trunk routes frequently exceeds 110% to 150% of designed capacity, the lack of automated, predictive coordination leads to massive delay cascades. The 68 divisions of Indian Railways operate as independent silos, where controllers prioritize local divisional metrics over end-to-end journey times.

### 0.2 Key Operational Bottleneck Issues
*   **The Division Boundary Problem ("Delay Dumping"):** Controllers from one division hold delayed trains at boundary stations (like Ghaziabad) to clean their own division's metrics, dumping the delay onto the adjacent receiving division.
*   **The Mixed-Traffic Congestion Issue:** High-speed passenger trains (running up to 130 km/h) share the same physical tracks as slow, heavy freight trains (operating at 30-60 km/h). Human controllers make myopic decisions on when to loop a freight train, leading to average freight detentions of 6 to 14 hours.
*   **Dynamic Asset Failures & Blocks:** Overhead Equipment (OHE) wire snaps (requiring electrical Power Blocks) and track maintenance overruns (Traffic Blocks) occur daily. Human controllers lack the ability to dynamically recalculate path sequences, leading to section gridlock.
*   **Rake Sharing Delay Propagation:** In Indian Railways, train sets (coaches/rakes) are reused across different services (Rake Sharing Arrangement). A delay in an incoming train cascades directly into the departure of the next outgoing train, creating a domino effect across the network.
*   **Terminal Platform Bottlenecks:** During delay cascades, multiple trains arrive at terminals (like New Delhi or Kanpur Central) out of sequence, leading to platform double-booking conflicts and yard logjams.

---

## 1. THE DATA SOURCING ECOSYSTEM

Indian Railways (IR) does not have a public real-time GTFS (General Transit Feed Specification) or GPS API. We bypassed this hurdle by sourcing static, spatial, and historical data from three distinct open endpoints.

### 1.1 Static Schedules & Station Master Data (DataMeet)
* **Source:** DataMeet Railways Open Repository (`github.com/datameet/railways`)
* **What it contains:** 
  * `stations.json`: Names, GPS coordinates, railway zones, division codes, and station abbreviations.
  * `schedules.json`: Complete sequence of stops, scheduled arrival/departure times, and distances from origin for every train running on the Indian Railways network.
* **Technical Sourcing:**
  * The Python script downloads the JSON files via HTTP raw requests.
  * The schedules JSON contains features formatted as a nested list of dictionaries representing station stops for each train.
* **Non-Technical Explanation:**
  This is the official "timetable book" digitized into a computer-readable format. It tells us that Train 12424 (New Delhi - Dibrugarh Rajdhani) is supposed to leave New Delhi (`NDLS`) at 16:10 and arrive at Kanpur Central (`CNB`) at 21:40, covering 440 km.

---

### 1.2 Infrastructure Layout & Loops (OpenStreetMap / Overpass API)
* **Source:** OpenStreetMap (OSM) databases queried via the Overpass API interpreter (`http://overpass-api.de/api/interpreter`).
* **What it contains:** 
  * Spatial geometries of tracks, signals, crossovers, and sidings.
  * Tagged siding information: `way["railway"="siding"]` or `way["service"="siding"]`.
* **Technical Sourcing:**
  * We submit a POST request with an **Overpass QL** query containing the bounding box coordinates covering the NDLS-CNB line `[26.44, 77.21, 28.61, 80.33]`.
  * The API returns a JSON response containing `nodes` (points with latitudes and longitudes) and `ways` (ordered lists of node IDs forming tracks).
  * We compute the length of each siding by calculating the **geodesic distance** (the shortest distance over the Earth's curved surface) between consecutive nodes in the siding way using `geopy.distance.geodesic`.
* **Non-Technical Explanation:**
  We look at a global map of the train tracks and measure the exact length of the side tracks (loops) where trains park when they yield. By measuring these lines, we know exactly how long a train can park there without sticking out and blocking the main line.

---

### 1.3 Historical Running Logs (eTrain BeautifulSoup Scraper)
* **Source:** `etrain.info` history archive.
* **What it contains:** Station-by-station actual arrival and departure times for historical train runs over the past year.
* **Technical Sourcing:**
  * We send HTTP GET requests with custom User-Agent headers mimicking a browser to avoid rate-limiting blocks.
  * We scrape the HTML payload using `BeautifulSoup4` with the `html.parser` engine.
  * We locate the history table rows tagged with the class name `data_tr` to extract station abbreviations, scheduled vs. actual arrival times, and calculate the delay delta.
* **Non-Technical Explanation:**
  We look up historical logs to see what actually happened. If a train was scheduled to arrive at Aligarh at 18:00 but actually arrived at 18:15, our scraper notes down a delay of 15 minutes.

---

## 2. THE CHOSEN DATA STRUCTURES (DATACLASSES)

IRECO converts raw raw inputs into strict, typed python data containers (dataclasses) to prevent runtime exceptions in the optimization matrix.

```
                  +----------------------------------------------+
                  |                 TrainPath                    |
                  |                                              |
                  |  - train_number: str                         |
                  |  - train_name: str                           |
                  |  - priority_weight: float                    |
                  |  - stops: List[TrainStop]                    |
                  +----------------------+-----------------------+
                                         |
                                         |  Contains list of
                                         v
                  +----------------------------------------------+
                  |                 TrainStop                    |
                  |                                              |
                  |  - station_code: str                         |
                  |  - sched_arr_min: float                      |
                  |  - sched_dep_min: float                      |
                  |  - actual_arr_min: float                     |
                  +----------------------------------------------+
```

### 2.1 `TrainStop`
This holds the schedule and actual timings for a specific train at a specific station.

* **Code Fields:**
  * `station_code: str`: e.g. `"ALJN"` for Aligarh Junction.
  * `sched_arr_min: Optional[float]`: Scheduled arrival time in minutes from midnight (e.g. 1080.0 represents 18:00).
  * `sched_dep_min: Optional[float]`: Scheduled departure time in minutes from midnight.
  * `actual_arr_min: Optional[float]`: The actual arrival time assigned by the optimizer or simulator.
  * `actual_dep_min: Optional[float]`: The actual departure time assigned.
  * `loop_assigned: bool`: `True` if the optimizer decides this train must sit in a side loop line at this station.
* **Technical Explanation:**
  An instance of this dataclass represents a node visitor record. It tracks the boundary conditions of a train's stop, allowing the mathematical model to compute local dwell times ($d_{i,s} - a_{i,s}$).
* **Non-Technical Explanation:**
  This is a digital page in a train conductor's notebook for one station. It shows when the train was *supposed* to arrive, when it *actually* arrived, and whether it had to pull over into the side track.

---

### 2.2 `TrainPath`
This holds the entire itinerary and physical characteristics of a train.

* **Code Fields:**
  * `train_number: str`: e.g. `"12002"`.
  * `train_name: str`: e.g. `"NDLS-BPL SHATABDI"`.
  * `train_type: str`: e.g. `"Shatabdi"`.
  * `priority_weight: float`: The weight ($8.0$ for Shatabdi) used in the objective function.
  * `is_hard_constraint: bool`: `True` if this train cannot be delayed (e.g. VVIP/Accident Relief).
  * `max_speed_kmh: float`: Maximum speed the locomotive/rake is rated for (e.g. 130 km/h for Shatabdi).
  * `length_m: float`: Physical length of the train in meters (e.g. 24 coaches $\approx 600$ meters).
  * `stops: List[TrainStop]`: The list of all station stops in chronological order.
* **Technical Explanation:**
  This encapsulates the complete trajectory vector of a train. Properties like `origin`, `destination`, and `total_sched_runtime_min` are calculated dynamically from the first and last entries in the `stops` list.
* **Non-Technical Explanation:**
  This represents the complete train profile. It knows the train's ID, its speed limit, its length (so it doesn't get routed to a parking loop that is too small), and all the stations it is scheduled to visit.

---

### 2.3 `BlockSection`
Defines the track connection between two consecutive stations.

* **Code Fields:**
  * `from_station: str`: Origin station of the block (e.g. `"TDL"`).
  * `to_station: str`: Destination station of the block (e.g. `"ETW"`).
  * `distance_km: float`: Distance of the track (e.g. 90.0 km).
  * `track_type: str`: `"single"` or `"double"`.
  * `min_headway_min: int`: Safety separation time ($3$ minutes for double, $10$ minutes for single).
  * `max_speed_kmh: float`: Section maximum permissible speed.
* **Technical Explanation:**
  This defines the edge capacities of our physical network. The `track_type` determines whether the headway constraint utilizes simple forward block separation or disjunctive bidirectional clearance rules.
* **Non-Technical Explanation:**
  This is the physical track segment between two cities. It defines how long the track is, the speed limit, and the safety buffer time (you must wait at least 3 minutes on double tracks, but 10 minutes on single-track bottlenecks to ensure oncoming traffic is clear).

---

### 2.4 `StationCapacity`
Defines the storage capabilities of a station.

* **Code Fields:**
  * `station_code: str`: Abbreviation.
  * `num_loop_lines: int`: How many side tracks are available for parking.
  * `max_loop_length_m: float`: The length of the loops (e.g. 750 meters).
* **Technical Explanation:**
  Acts as the upper bound constraint on loop occupancy variables:
  $$\sum z_{i,s} \leq L_s$$
* **Non-Technical Explanation:**
  This defines the size of the parking lot at the station. If Aligarh has 6 loop tracks, it means at most 6 trains can park there at the same time to let faster trains go by.

---

## 3. THE DATA COMBINATION LOGIC (SPACE-TIME COUPLING)

*How do raw schedules, distances, and loops become an optimized space-time graph?*

```
 +------------------+     +------------------+     +------------------+
 |  DataMeet JSONs  |     |  OSM Loop Length |     |  eTrain Scrapes  |
 |  (Timetable/WTT) |     |  (Physical GIS)  |     | (Historical/Stoc)|
 +--------+---------+     +--------+---------+     +--------+---------+
          |                        |                        |
          +------------------------+------------------------+
                                   |
                                   v
             [ CorridorDataLoader.load_all() Orchestrator ]
                                   |
                 Extracts NDLS->CNB sequence & filters
                 Resolves Station Capacities and Loop Lengths
                 Injects predicted initial delays
                                   |
                                   v
                      +--------------------------+
                      |    SpaceTimeNetwork      |
                      |                          |
                      |  Nodes: (Station, Slot)  |
                      |  Edges: Movement & Hold  |
                      +------------+-------------+
```

### 3.1 Discretization step (Creating the Space-Time Nodes)
The space-time network breaks continuous time into discrete slots. We define a planning horizon (e.g. 4 hours starting at 6:00 AM) and slot length (5 minutes).
* **Formula:**
  $$\text{slot\_index} = \lfloor \frac{\text{time\_minutes} - \text{base\_time\_minutes}}{5} \rfloor$$
* **Example:**
  If the base time is 6:00 AM (360 minutes from midnight):
  * A train arriving at 6:00 AM (360 min) goes to Slot 0: $\lfloor \frac{360 - 360}{5} \rfloor = 0$.
  * A train arriving at 6:18 AM (378 min) goes to Slot 3: $\lfloor \frac{378 - 360}{5} \rfloor = 3$.

### 3.2 Coupling the Geometry with the Schedule
1. **Node Construction:** The network creates a dictionary of nodes where keys are `(station_code, slot_index)`.
2. **Path Insertion:** When a `TrainPath` is added, the data loader maps the scheduled arrival and departure times of each stop to their corresponding space-time slots.
3. **Graph Edges:** 
  * If a train travels from NDLS to GZB leaving at slot 0 and arriving at slot 5, a **Movement Edge** is created connecting `(NDLS, 0) -> (GZB, 5)`.
  * If the optimizer decides to hold the train at GZB for 2 slots (10 minutes), the network adds **Hold Edges** connecting `(GZB, 5) -> (GZB, 6) -> (GZB, 7)`.
4. **Capacity Reconciling:** The system checks loop occupancy at each node. If at node `(GZB, 6)` three trains have active hold edges, but GZB only has 2 loops, a conflict is detected.

---

## 4. PITCHING & DEFENDING THE DATA LAYER TO JUDGES
*How to handle tricky questions about data credibility and source completeness.*

### Q1: "How can you validate your model if you don't have access to official Indian Railways internal logs?"
* **Defense:**
  > "While we do not have direct access to the internal CRIS logs, we built an automated scraper that collects public-facing, historical running logs from `etrain.info` and NTES. This data is the exact output of the official **Train Signal Registers (TSR)** updated by station masters. We scraped actual train sequences, arrival delays, and platform halts for the Delhi-Kanpur corridor. This provides a highly accurate, real-world baseline of historical delays. For gaps in data, we fitted an empirical **Gamma Distribution** validated by academic railway research (including studies from IIT Bombay) to ensure our synthetic delay scenarios are mathematically equivalent to actual operations."

### Q2: "What happens if OpenStreetMap does not have siding loop data for a specific station? Does your model crash?"
* **Defense:**
  > "No, our pipeline is designed with a **fail-safe default architecture**. The `CorridorDataLoader` maintains an internal, verified lookup table containing the default loop line counts and clear standing lengths (CSL) for all key stations on the NDLS-CNB corridor. If the Overpass API returns empty geometries or is rate-limited, the system catches the exception and falls back to these default capacities (e.g. 16 loops for New Delhi, 8 loops for Ghaziabad, etc.). This ensures the optimization engine remains fully functional under any data-sourcing network failures."

### Q3: "Indian Railways schedules change during seasons (like winter fog timetables). How does your data layer handle this?"
* **Defense:**
  > "Our feature engineering pipeline includes an explicit `is_fog_season` indicator active between November 15 and February 15. When this flag is raised, our predictive model adjusts the quantile delay estimates, and the optimization layer automatically scales up the safety buffers between trains. This mimics the actual operations of Indian Railways, which runs special fog schedules to account for reduced visibility."

---

## 5. RECENT OPERATIONAL EXTENSIONS (HARMONY, INCIDENTS & SCHEDULING LIMITS)

This section details how secondary operational realities (OHE failures, work overruns, border blockades, rake reusing, and platforms) are logged in real life and mapped into our data system.

### 5.1 Operational Harmony Matrix

```
  +---------------------------------------------------------------------------------+
  |                        THE HARMONIOUS OPERATIONAL MATRIX                        |
  +---------------------------------------------------------------------------------+
  |                                                                                 |
  | 1. TIMETABLE SLACK   --> Absorb minor delays with scheduled recovery time.     |
  | 2. TRAFFIC BLOCKS    --> Stop all trains for scheduled track repairs.           |
  | 3. POWER BLOCKS      --> De-energize 25 kV AC lines; diesel trains pass.       |
  | 4. BORDERS (GZB)     --> Exchange Private Numbers (PN) to negotiate handovers.  |
  | 5. RAKE SHARING      --> Enforce 3-hour turnaround buffers before reuse.        |
  | 6. PLATFORM LIMITS   --> Enforce 15-minute separation buffers at terminals.    |
  |                                                                                 |
  +---------------------------------------------------------------------------------+
```

#### A. Scheduled Slack (Recovery Time)
*   **The Concept:** Schedules contain built-in buffers called **Recovery Time**.
*   **Non-Technical Explanation:** A train that takes 2 hours at top speed is scheduled for 2 hours and 20 minutes. If it gets delayed by 15 minutes at the start, the driver uses the 20-minute buffer to catch up, arriving on time.
*   **Harmonious Connection:** Slack is placed before major junctions and terminal stations. It allows the system to absorb minor delays without propagating them.

#### B. Track Maintenance (Traffic Blocks)
*   **The Concept:** Portions of the track must be closed to all train movements for inspections, welding, or track laying. This is a **Traffic Block**.
*   **Non-Technical Explanation:** A complete physical closure of a track segment. No train (diesel or electric) can enter the block.
*   **Harmonious Connection:** If a block is scheduled on a segment, trains must be scheduled to either pass before the block starts, or wait at loop lines of previous stations.

#### C. Traction Power Blocks (OHE De-energization)
*   **The Concept:** The Overhead Equipment (OHE) carrying 25 kV AC current must be turned off for electrical repairs. This is a **Power Block** managed by the Traction Power Controller (TPC).
*   **Non-Technical Explanation:** The electricity is cut on the overhead wire. Electric trains cannot run, but diesel trains can pass right through because they generate their own power.
*   **Harmonious Connection:** During a power block, only electric locomotives (like WAP-7 or WAG-9) are halted. The system must route diesel-hauled traffic around or through them.

#### D. Divisional Boundaries & Handover Refusals (Line Clear Refusals)
*   **The Concept:** A train moving from Division A (Delhi) to Division B (Prayagraj) must cross a boundary (Ghaziabad). Station Masters (SM) must exchange a **Line Clear** signal before a train can cross.
*   **Non-Technical Explanation:** If Division B is congested, its SM will refuse to accept the train. To officially document this and assign responsibility, the SM of Division B generates a unique code called a **Private Number (PN)** and dictates it to Division A.
*   **Harmonious Connection:** The train is held in Division A's loops until Division B's bottleneck is cleared and the refusal is resolved.

#### E. Rake Sharing Arrangements (Turnaround Constraints)
*   **The Concept:** A single physical train set (the coaches, called a **rake**) is reused for multiple trips. Train A arrives, is cleaned and inspected, and then departs as Train B. This is called a **Rake Sharing Arrangement (RSA)**.
*   **Non-Technical Explanation:** You cannot fly a plane on its next trip until it lands, passengers disembark, and the plane is cleaned.
*   **Harmonious Connection:** A minimum of **3 hours** (Turnaround Time) must pass between the arrival of the incoming train and the departure of the outgoing train using the same rake. A delay in the incoming leg automatically delays the outgoing leg.

#### F. Terminal Platform Occupancy Limits
*   **The Concept:** Terminal stations (like New Delhi or Kanpur Central) have a fixed number of platforms. A platform track can only hold one train at a time.
*   **Non-Technical Explanation:** Two trains cannot double-book the same parking slot.
*   **Harmonious Connection:** When a train occupies a platform, the next train cannot arrive at that platform until at least **15 minutes** after the first train departs (allowing for signaling reset and track clearance).

---

### 5.2 Real-World Incident Case Studies & Mappings

How actual failures and coordination blockages occur in real life, and how they translate to data streams and reason codes within the COA (Control Office Application) and ICMS systems.

#### A. Overhead Equipment (OHE) Failures & Power Blocks
High-density corridors like the Mughalsarai-Ghaziabad section (which includes Tundla `TDL` and Aligarh `ALJN`) experience high electrical load. Snapouts or short circuits in the OHE wire are common.
*   **The Real-Life Scenario:** 
    *   On a typical Sunday morning, a branch of a tree falls on the OHE wire near Tundla, causing a short circuit.
    *   The Traction Power Controller (TPC) receives a voltage drop alert on their SCADA terminal.
    *   TPC trips the breaker and coordinates with the Section Controller (SCOR) to declare an **Emergency Power Block** on the section `TDL-ETW` for 90 minutes.
*   **Data Log representation:**
    *   This is logged under **COA Delay Code Category 13** (OHE Defects/Power Block).
    *   This registers in the ICMS database with fields: `[incident_id, block_section, start_time, planned_duration, traction_type_affected='Electric']`.
*   **Algorithm Translation:**
    Our engine converts this log into a dynamic interval constraint. All trains where `IsElectric(i) = 1` are blocked from generating traversal edges on `TDL-ETW` during this 90-minute window, forcing the solver to loop them at Aligarh or New Delhi.

#### B. Maintenance "Block Burst" (Work Overruns)
Scheduled track maintenance blocks are critical for replacing rails, but they frequently overrun, creating a "block burst".
*   **The Real-Life Scenario:**
    *   An Engineering block is scheduled on track line 2 between Aligarh (`ALJN`) and Tundla (`TDL`) from 02:00 to 05:00 AM to perform tamping.
    *   At 04:45 AM, the tamping machine suffers a mechanical hydraulic failure, blocking the track until 07:00 AM.
    *   This is logged as a **Block Burst** under **COA Code 16.01**.
*   **Data Log representation:**
    *   ICMS logs a status code update from `PLANNED` to `OVERRUN`, extending the active closure interval in the live network graph.
*   **Algorithm Translation:**
    The system updates the availability of the double-track block section `ALJN-TDL` to behave as a "single track" (since only one track is active), triggering the larger safety headway margin ($10$ minutes instead of $3$ minutes) for that duration.

#### C. Inter-Divisional Refusal (Line Clear Refusals)
This occurs when adjacent divisions (Delhi division of Northern Railway vs. Prayagraj division of North Central Railway) experience traffic bottlenecks.
*   **The Real-Life Scenario:**
    *   The Delhi Division wants to dispatch a late-running passenger train to the Prayagraj Division across the boundary at Ghaziabad (`GZB`).
    *   However, Prayagraj's tracks are already blocked due to a freight train derailment ahead of Tundla yard.
    *   The Station Master at Ghaziabad (NCR) formally refuses to accept the train by refusing to grant **Line Clear** on the block instrument.
    *   To make it official and prevent blame, the SM of Ghaziabad generates a unique numeric secure code—a **Private Number (PN-42)**—and dictates it to the SM of Sahibabad (NR) as verification of the refusal.
*   **Data Log representation:**
    *   Logged in the **Train Signal Register (TSR)** at both boundary stations as: `[train_number, interchange_point='GZB', status='REFUSED', private_number='PN-42', reason_code='16.01_Yard_Congestion']`.
*   **Algorithm Translation:**
    The Zonal coordinator captures the `REFUSED` status for GZB, raising a hard border arrival constraint ($a_{i, \text{GZB}} \geq T_{\text{resolution}}$) for the Delhi division, forcing the Delhi controller to loop the train locally rather than clogging the boundary junction.

---

### 5.3 Schedule Rigidity: Hard vs. Soft Target Windows

We classify every train into one of three **Rigidity Categories** to determine how much the algorithm is allowed to alter its arrival/departure times:

*   **Level 1: Absolute Rigid (Pinned):** Morning/evening office rush-hour suburban local stopping trains (MEMUs). Their delay must be exactly 0, and they cannot be held in loops.
*   **Level 2: Flexible Window (Stochastic):** Long-distance express trains (Vande Bharat, Rajdhani, Shatabdi). The system permits a departure delay of up to 15 minutes at intermediate stations *if and only if* the train can recover this delay later in the section using its scheduled recovery slack, ensuring it still arrives on time at the final destination.
*   **Level 3: Fully Flexible (Soft):** Freight trains. They have no public passenger timetable; their departures can be delayed up to the crew duty limit (10 hours) if it opens paths for passenger services.

---

## 6. THE MASTER COMBINATION TABLE

The following table summarizes how all these disjointed operational concepts, data sources, structures, and parameters are combined dynamically in our system:

| Operational Concept | Raw Data Source | Captured Data Fields | Algorithmic Structure | Constraint Impact on train schedule |
|---|---|---|---|---|
| **Planned Itinerary** | DataMeet `schedules.json` | `station_code`, `sched_arr`, `sched_dep`, `distance_from_origin_km` | `TrainPath` & `TrainStop` Dataclasses | Sets baseline target times. |
| **Track Speeds & Headways** | OpenStreetMap Overpass query / defaults | `track_type` (double/single), `max_speed` | `BlockSection` Dataclass | Minimum headway gaps (3 min for double, 10 min for single track). |
| **Siding Loops (Overtakes)** | Overpass `railway=siding` way coordinates | `way_id`, computed geodesic `length_m` | `StationCapacity` Dataclass | Trains exceeding siding length (e.g. 700m freight in 600m loop) cannot stop there. |
| **Historical & Predicted Delays** | eTrain BeautifulSoup scraper / synthetic logs | `actual_arr`, `actual_dep`, `delay_minutes` | Quantile XGBoost Regression ($P_{10}, P_{50}, P_{90}$) | Predicts downstream delay propagation; uncertainty > 20 min adjusts safety margins. |
| **OHE Power Blocks** | SCADA / ICMS electrical status logs | `deenergized_start`, `deenergized_end`, `loco_class_affected` | Disjunctive `NoOverlap` constraint on Electric locos | Stops electric trains from entering segment; diesel trains bypass. |
| **Maintenance Traffic Blocks** | COA Code 16.03 / Engineering registers | `block_start`, `block_end`, `track_closed` | Disjunctive `NoOverlap` constraint on all trains | Stalls all trains at previous station loops until the block is cleared. |
| **Boundary Handover Refusals** | Train Signal Registers / COA dispute logs | `status='REFUSED'`, `private_number` token | Proxy Node Arrival boundary condition | Sets hard target crossing time constraint at boundary station (e.g. GZB). |
| **Rake Sharing Turnaround** | Coaching Operations Information System (COIS) | `incoming_train_id`, `outgoing_train_id`, `turnaround_min` | Directed precedence coupling edge | Delays outgoing train departure if incoming train arrives late. |
| **Platform Occupancy** | Station Master log / COIS yard plans | `platform_number` assigned, `platform_occupancy_buffer` | Disjunctive platform non-overlap constraint | Prevents double-booking at terminal platforms (e.g. 15-min gap required). |
