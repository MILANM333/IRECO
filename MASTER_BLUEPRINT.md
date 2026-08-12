# Indian Railways — AI/ML Operational Optimization System
### Master Blueprint, Data Architecture & Implementation Reference

> **Last Updated:** 2026-08-08  
> **Status:** Active Development  
> **Goal:** Build a Data-Driven Discrete-Event Simulation (DES) + MILP/RL optimization engine to reduce total network delay by 15–35%

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Human Hierarchy & Command Structure](#2-human-hierarchy--command-structure)
3. [Regulatory Framework & Rulebooks](#3-regulatory-framework--rulebooks)
4. [Physical System Mechanics & Signaling](#4-physical-system-mechanics--signaling)
5. [Enterprise Information & Software Stack](#5-enterprise-information--software-stack)
6. [Root Causes & AI Research Gap](#6-root-causes--ai-research-gap)
7. [Data Sources & Ingestion Architecture](#7-data-sources--ingestion-architecture)
8. [Structural Data Schemas](#8-structural-data-schemas)
9. [Graph Construction & Simulation Engine](#9-graph-construction--simulation-engine)
10. [MILP Mathematical Formulation & Solver](#10-milp-mathematical-formulation--solver)
11. [ML/AI Model Architecture](#11-mlai-model-architecture)
12. [Project File Structure & Codebase Layout](#12-project-file-structure--codebase-layout)
13. [Architecture Comparison Matrix](#13-architecture-comparison-matrix)
14. [Development Roadmap](#14-development-roadmap)

---

## 1. Executive Summary

Indian Railways (IR) is one of the world's largest railway networks:

| Metric | Value |
|---|---|
| Route kilometers | ~68,000 km |
| Daily passenger trains | ~13,000 |
| Daily freight trains | ~8,000 |
| Passengers per day | ~24 million |
| Divisions | 68 |
| Zones | 17 |

**Core problem:** All live train dispatching, routing, and overtake decisions are executed **manually by human Section Controllers**. Network utilization on major trunk routes exceeds **110-150% of designed capacity**. Mixed traffic (130 km/h passenger vs. 30-60 km/h freight on the same rails) creates compounding bottlenecks.

**Research finding:** Replacing manual dispatching with Data-Driven DES + MILP optimization can reduce total network delay by **15-35%** (IIT Bombay, IIT Kharagpur, RITES studies).

**Current reality:** No autonomous AI dispatcher is live on IR today. Every signal clearance and train hold is a human command.

---

## 2. Human Hierarchy & Command Structure

### Administrative Command Chain

```
Railway Board (New Delhi)
  └── Zonal Headquarters (17 Zones)
       └── Zonal Punctuality Control Room
            └── Divisional Control Office (68 Divisions)
                 └── Chief Controller (CHC) / Sr. DOM
                      └── Deputy Chief Controller (Dy. CHC)
                           └── Section Controllers (SCOR)
                                ├── Station Masters (SM)
                                ├── Loco Pilots & Guards
                                └── Control Desk Specialists (TPC, S&T, C&W)
```

### Divisional Control Room Desk Structure

```
                  +-------------------------------------------+
                  |     Deputy Chief Controller (Dy. CHC)     |
                  |   (Shift Supervisor - Network Resolution)  |
                  +-------------------------------------------+
                                        |
    +---------------+---------------+---------------+---------------+
    |               |               |               |               |
+----------+  +----------+  +----------+  +----------+  +----------+
| Section  |  | Traction |  | Signal & |  | C&W Ctrl |  |  Eng /   |
| Ctrl     |  | Power    |  | Telecom  |  | (Rolling |  |  Track   |
| (SCOR)   |  | (TPC)    |  | (S&T)    |  |  Stock)  |  |  Safety  |
+----------+  +----------+  +----------+  +----------+  +----------+
Train Orders  OHE Lines    Signals/Pts   Mechanicals   Track Blocks
```

### Role Descriptions

| Role | Scope | Key Responsibility |
|---|---|---|
| **Sr. DOM / DOM** | Division | Traffic performance, freight loading, punctuality KPIs |
| **Chief Controller (CHC)** | Division | Administrative head across shifts |
| **Deputy Chief Controller (Dy. CHC)** | Division | Shift supervisor; resolves inter-section deadlocks; negotiates with adjacent divisions |
| **Section Controller (SCOR)** | 100-200 km section | Minute-by-minute holds, overtakes, crossings, loop-line routing |
| **Traction Power Controller (TPC)** | Division | 25 kV AC OHE monitoring; sub-station trips; neutral section faults |
| **S&T Controller** | Division | Track circuits, point machines, EI system health, repair ETAs |
| **C&W Controller** | Division | Rolling stock mechanics; hot axles, brake binding alerts |
| **Station Master (SM)** | Station | Receives SCOR orders; operates Electronic Interlocking (EI) panel |
| **Loco Pilot & Guard** | Train | Operates train per visual signals, KAVACH indicators, speed rules |

---

## 3. Regulatory Framework & Rulebooks

Every dispatching decision is bound by statutory manuals:

| Document | Issued By | Key Contents |
|---|---|---|
| **Working Time Table (WTT)** | Zonal HQ (periodic) | Master timetables, scheduled overtakes, section running times per loco type (WAP-7 vs. WAG-9), PSRs, loop lengths, platform capacities |
| **General & Subsidiary Rules (G&SR)** | Ministry of Railways | Signal aspect meanings (Red/Yellow/Double-Yellow/Green), max speeds during equipment failures, fog protocols, emergency protection |
| **Block Working Manual** | Ministry of Railways | Absolute and Automatic block protocols for granting, verifying, and revoking track access between adjacent stations |

---

## 4. Physical System Mechanics & Signaling

### Track Topology

```
             Main Line (Fast Express Passes Through)
        ---------------------------------------------------->
       /                                                     \
SM -- O======= Loop Line (Slow Freight / Local Waiting) ======O -- SM
```

| Infrastructure Element | Detail |
|---|---|
| **Main Line** | Primary high-speed track for through-traffic |
| **Loop Lines** | Auxiliary side tracks; standard length **750 m** (24 coaches or 59 wagons) |
| **Long Loops** | Modern expansion: **1,500 m** to park two freight trains simultaneously |
| **Turnouts/Points** | Motorized switches; speed restricted to 15-30 km/h over point |

### Signaling Systems

| System | Description | Usage |
|---|---|---|
| **Absolute Block** | One train per block section between two stations; Station Masters use Block Instruments | Lower-density routes |
| **Automatic Block** | Track circuits / axle counters divide route into shorter segments; signals auto-update | High-density corridors |
| **CTC (Centralized Traffic Control)** | Single desk controls signals & points across 50-200 km | Heavy suburban/trunk |
| **KAVACH (ATP)** | Radio-frequency ATP; auto-brakes on SPAD or over-speed | Nationwide rollout in progress |

### Signal Aspects (Automatic Block)

| Aspect | Meaning |
|---|---|
| RED | Stop - next segment occupied |
| YELLOW | One segment ahead clear - restricted speed, prepare to stop |
| DOUBLE YELLOW | Two segments ahead clear - attention speed |
| GREEN | Three+ segments ahead clear - full permissible speed |

---

## 5. Enterprise Information & Software Stack

### System Integration Overview

```
                       ISRO GSAT-14 Satellite
                               |
                    [Loco Onboard RTIS GPS]
                    (30-second telemetry ping)
                               |
+-------------------------------------------------------------+
|            CONTROL OFFICE APPLICATION (COA)                 |
|   Central Integration Display - Used by Section Controllers  |
+-------------------------------------------------------------+
       |                    |                    |
       v                    v                    v
[FOIS (Freight)]    [ICMS (Coaching)]    [BDMS (Maintenance)]
Rake Tracking        Rake Composition     Track Block Grants
Wagon Load/dest.     Maint. Schedules     Signal/OHE Blocks
Crew Hours           Standby Swaps        Speed Restrictions
```

### Software Systems

| System | Full Name | Function |
|---|---|---|
| **COA** | Control Office Application | Core SCOR workspace; dynamic time-distance control charts (distance Y-axis, time X-axis); scheduled vs. actual trajectories |
| **RTIS** | Real-Time Train Info System | Onboard GPS to ISRO GSAT-14 to COA auto-plot; 30-second interval; no manual intervention |
| **FOIS** | Freight Operations Information System | Freight asset tracking; rake location, commodity, customer orders, crew duty limits (10-hour rule) |
| **ICMS** | Integrated Coaching Management System | Passenger train-set management; rake positioning, maintenance schedules (IOH/POH), rake swaps |
| **BDMS/BMS** | Block & Disconnection Management System | Track maintenance coordination; Civil/S&T/Electrical block requests; SCOR approval workflow |
| **PAM** | Punctuality Analysis & Monitoring | Post-facto analytics; delay categorization (primary vs. secondary knock-on); departmental attribution |

---

## 6. Root Causes & AI Research Gap

### Root Cause Analysis

| Problem | Mechanism | Impact |
|---|---|---|
| **Divisional Sub-Optimization** | SCORs evaluated on local division KPIs - incentive to "delay dump" across boundaries | Trains idle at boundary junctions for hours |
| **Cognitive Overload** | Major disruptions - 30+ trains lose slots - human cannot compute optimal permutations | Coarse heuristic: park all freight, keep express moving - freight idle 8-14 hours |
| **Mixed Traffic Speed Variance** | 130 km/h passenger + 40 km/h freight on same rails - cascade slot conflicts | One delayed express forces 5-10 freight trains into loops |
| **Non-Cooperative Game Theory** | Dy. CHC from adjacent divisions negotiate via telephone - no shared global state | Sub-optimal cross-boundary decisions, knock-on delays propagate |
| **Manual CTC Interface** | Humans click signals; single-point cognitive failure under stress | Error probability spikes during multi-incident scenarios |

### AI Research vs. Live Deployment

| Question | Answer |
|---|---|
| **Is an autonomous AI dispatcher live on IR?** | No. Every signal and hold is a human command. |
| **COA Decision Support System (DSS)?** | Passive graphing tool only. Projects linear trajectories - no multi-train optimization. |
| **Where do 15-35% gains come from?** | Published simulation studies (IIT Bombay, IIT Kharagpur, RITES, international OR). Models use MILP or RL on network replicas. |
| **What is the gap?** | No real-time data API - no live feedback loop - no autonomous deployment. |

---

## 7. Data Sources & Ingestion Architecture

### Data Source Inventory

| # | Source | URL | Data | Freshness | Access | Quality |
|---|---|---|---|---|---|---|
| 1 | **DataMeet Railways GitHub** | github.com/datameet/railways | ~8,900 stations (GeoJSON), ~11,000 trains, ~186,000 schedule stops | **STALE: 2014-2016** — no modern trains (e.g., Vande Bharat) | Free / CC0 | Seed dataset only; not suitable as current timetable |
| 2 | **NTES (National Train Enquiry)** | enquiry.indianrail.gov.in | Live status, PNR, running status | Real-time (30s from RTIS) | **No public API**; CAPTCHA-protected web portal | Authoritative but inaccessible programmatically |
| 3 | **RailRadar (Unofficial API)** | railradar.in | Last reported station + delay minutes per train | Near-real-time | Self-serve API key; unofficial; not IR-affiliated | Unofficial; rate-limited |
| 4 | **IndianRailAPI (Commercial)** | indianrailapi.com | Train route, live status, PNR (scraper-based) | Near-real-time | Paid API key (free test tier) | Unofficial; fragile |
| 5 | **data.gov.in** | data.gov.in | Aggregate annual stats: punctuality index, freight loading, accidents | Annual/Quarterly | Free (OGD API registration) | Official but coarse — zonal totals only |
| 6 | **Kaggle — Delay Dataset (ML-ready)** | kaggle.com/anuragr | 300,000+ journey records with distance, weather, congestion, delay | Static (2016-2025 era) | Free (account needed) | Best for ML model training |
| 7 | **Kaggle — Schedule Dataset** | kaggle.com/sripaad | 186K schedule rows, 11K trains (from DataMeet/data.gov.in) | Static (2016-era) | Free (account needed) | Good for route/timetable analysis |
| 8 | **OSM Overpass API** | overpass-api.de | Rail track geometry, station nodes, electrification, gauge | Continuously updated by OSM volunteers | Free / ODbL | Excellent for geometry; most comprehensive source |
| 9 | **Geofabrik India Extract** | download.geofabrik.de/asia/india.html | Full India OSM extract (.osm.pbf, 700 MB-1.2 GB) | Daily builds | Free / ODbL | Best bulk geometry download |
| 10 | **IRCTC Annual Stats** | indianrailways.gov.in | Annual Statistical Statements (PDF/Excel); traffic, revenue, accidents | Annual (FY basis) | Free download | Authoritative; not machine-readable |

> [!IMPORTANT]
> **No public RTIS/GPS API exists.** Raw lat/lon from ISRO GAGAN satellite telemetry is internal to CRIS only. The best publicly accessible live data is "last reported station + delay minutes" via unofficial APIs or NTES web portal.

> [!WARNING]
> **DataMeet GitHub is unmaintained** (last commits ~2014-2016). It is suitable as a structural seed for station nodes and route topology, but must be supplemented with current WTT data (parsed from official IR PDFs) for accurate timetables.

> [!NOTE]
> **No GTFS (General Transit Feed Specification) real-time feed exists for Indian Railways** — a major gap compared to most developed-country railways. This means no drop-in GTFS-RT integration; all pipelines must be custom-built.

### Ingestion Architecture

```
+------------------------------------------------------------------+
|                    DATA INGESTION PIPELINE                        |
+------------------------------------------------------------------+
|                                                                    |
|  DataMeet GitHub -----> Static Timetables, Station GeoJSON        |
|  OSM Overpass --------> Physical Track Geometry, Switch Nodes     |
|  NTES Scraper --------> Live Train Status, Delay Minutes          |
|  Kaggle CSVs ---------> Historical Delay Distributions            |
|  data.gov.in ---------> Aggregate Zone-Level Performance Stats    |
|                                                                    |
+---------------------------+--------------------------------------+
                             |
                             v
            +------------------------------------+
            |   Pandas DataFrames + SQLite       |
            |   (cleaned, normalized data)       |
            +------------------------------------+
                             |
             +---------------+---------------+
             v                               v
 +------------------+           +---------------------+
 |  NetworkX Graph  |           |   SimPy Simulator   |
 |  (Track Topology)|           |   (DES Engine)      |
 +------------------+           +---------------------+
             |                               |
             +---------------+---------------+
                             v
            +------------------------------------+
            |   OR-Tools / PuLP Optimizer        |
            |   (MILP / CP-SAT)                  |
            +------------------------------------+
                             |
                             v
            +------------------------------------+
            |   ML Model Layer                   |
            |   (Delay Prediction + RL)          |
            +------------------------------------+
```

### Complete Data Ingestion Script

```python
# data/ingest_data.py
import requests
import pandas as pd
import json
import sqlite3
import time
from pathlib import Path

class RailwayDataIngestor:
    """
    Multi-source data ingestion pipeline for Indian Railways operational data.
    
    Sources:
      - DataMeet GitHub   -> static timetables and station metadata
      - OSM Overpass API  -> physical track geometry
      - NTES              -> live train status (web scrape / unofficial)
    """

    DATAMEET_STATIONS  = "https://raw.githubusercontent.com/datameet/railways/master/stations.json"
    DATAMEET_SCHEDULES = "https://raw.githubusercontent.com/datameet/railways/master/schedules.json"
    OVERPASS_URL       = "https://overpass-api.de/api/interpreter"
    DB_PATH            = "data/railways.db"

    def __init__(self):
        Path("data").mkdir(exist_ok=True)
        self.conn = sqlite3.connect(self.DB_PATH)

    def fetch_static_schedules(self) -> tuple:
        """Fetches station metadata and full static train schedules."""
        print("Fetching DataMeet Station & Schedule data...")

        stations_resp  = requests.get(self.DATAMEET_STATIONS,  timeout=30).json()
        schedules_resp = requests.get(self.DATAMEET_SCHEDULES, timeout=30).json()

        stations_list = []
        for feature in stations_resp.get('features', []):
            props  = feature['properties']
            coords = feature['geometry']['coordinates']
            stations_list.append({
                'station_code': props.get('code'),
                'station_name': props.get('name'),
                'state':        props.get('state'),
                'zone':         props.get('zone'),
                'longitude':    coords[0],
                'latitude':     coords[1],
            })

        stations_df  = pd.DataFrame(stations_list).dropna(subset=['station_code'])
        schedules_df = pd.DataFrame(schedules_resp)
        print(f"  Loaded {len(stations_df)} stations, {len(schedules_df)} schedule entries.")

        stations_df.to_sql('stations',  self.conn, if_exists='replace', index=False)
        schedules_df.to_sql('schedules', self.conn, if_exists='replace', index=False)
        return stations_df, schedules_df

    def fetch_track_geometry(self, min_lat, min_lon, max_lat, max_lon) -> dict:
        """Queries OSM Overpass API for physical rail track geometry in a bounding box."""
        print(f"Querying OSM Overpass: bbox [{min_lat},{min_lon} to {max_lat},{max_lon}]")
        query = f"""
        [out:json][timeout:60];
        (
          node["railway"="station"]({min_lat},{min_lon},{max_lat},{max_lon});
          way["railway"="rail"]({min_lat},{min_lon},{max_lat},{max_lon});
        );
        out body;
        >;
        out skel qt;
        """
        response = requests.get(self.OVERPASS_URL, params={'data': query}, timeout=90)
        response.raise_for_status()
        data = response.json()
        print(f"  Retrieved {len(data.get('elements', []))} OSM elements.")
        return data

    def fetch_ntes_train_status(self, train_number: str) -> dict:
        """
        Fetches live train running status from NTES unofficial JSON endpoint.
        NOTE: Unofficial endpoint - may break. Fall back to selenium scraping if needed.
        """
        url = f"https://etrain.info/train/{train_number}/live"
        try:
            resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"  [WARN] NTES fetch failed for {train_number}: {e}")
        return None


if __name__ == "__main__":
    ingestor = RailwayDataIngestor()
    stations_df, schedules_df = ingestor.fetch_static_schedules()
    osm_data = ingestor.fetch_track_geometry(
        min_lat=25.5, min_lon=76.0,
        max_lat=29.0, max_lon=81.0
    )
    print(f"OSM elements: {len(osm_data.get('elements', []))}")
```

---

## 8. Structural Data Schemas

### Schema 1: Station Node (schemas/station_node.json)

```json
{
  "node_id": "NDLS_NODE_01",
  "station_code": "NDLS",
  "station_name": "New Delhi",
  "division": "Delhi (DLI)",
  "zone": "NR",
  "coordinates": { "latitude": 28.6139, "longitude": 77.2167 },
  "tracks": {
    "main_lines": 4,
    "loop_lines": 16,
    "max_loop_length_meters": 750.0
  },
  "interlocking_type": "Electronic",
  "is_junction": true,
  "connecting_nodes": ["GZB_NODE_01", "TKD_NODE_01"],
  "platform_count": 16,
  "has_pit_line": true,
  "crew_changing_point": true
}
```

### Schema 2: Track Edge (schemas/track_edge.json)

```json
{
  "edge_id": "EDGE_NDLS_GZB_01",
  "source_node": "NDLS_NODE_01",
  "target_node": "GZB_NODE_01",
  "distance_km": 25.6,
  "max_permissible_speed_kmh": 130.0,
  "number_of_tracks": 2,
  "signaling_system": "Automatic_Block",
  "block_sections_count": 8,
  "kavach_enabled": true,
  "electrification": "25kV_AC",
  "permanent_speed_restrictions": [
    { "location_km": 14.2, "speed_limit_kmh": 75.0, "reason": "bridge_approach" }
  ]
}
```

### Schema 3: Train Schedule Event (schemas/schedule_event.json)

```json
{
  "train_number": "12004",
  "train_name": "Lucknow Swarna Shatabdi Express",
  "train_type": "Shatabdi",
  "priority_rank": 1,
  "max_speed_kmh": 130,
  "loco_class": "WAP-7",
  "rake_length_coaches": 18,
  "total_length_meters": 420.0,
  "schedule": [
    {
      "sequence_number": 1,
      "station_code": "NDLS",
      "scheduled_arrival": null,
      "scheduled_departure": "06:10:00",
      "distance_from_origin_km": 0.0,
      "platform_number": 1
    },
    {
      "sequence_number": 2,
      "station_code": "GZB",
      "scheduled_arrival": "06:48:00",
      "scheduled_departure": "06:50:00",
      "distance_from_origin_km": 25.6,
      "platform_number": 3
    }
  ]
}
```

### Schema 4: Delay Event Log (schemas/delay_event.json)

```json
{
  "event_id": "DEL_20240315_12004_GZB",
  "train_number": "12004",
  "station_code": "GZB",
  "date": "2024-03-15",
  "scheduled_arrival": "06:48:00",
  "actual_arrival": "07:12:00",
  "delay_minutes": 24,
  "primary_cause": "Signal_Failure",
  "responsible_department": "S&T",
  "is_knock_on_delay": false,
  "preceding_delayed_train": null
}
```

---

## 9. Graph Construction & Simulation Engine

### Network Graph Builder (src/build_graph.py)

```python
# src/build_graph.py
import networkx as nx
import pandas as pd

def build_railway_network(stations_df: pd.DataFrame, schedules_df: pd.DataFrame) -> nx.DiGraph:
    """
    Transforms raw station and schedule data into a NetworkX directed spatial graph.
    Nodes  -> Railway stations (with loop capacity, coordinates, interlocking type)
    Edges  -> Track segments between consecutive stops of each train
    """
    G = nx.DiGraph()

    for _, row in stations_df.iterrows():
        if pd.isna(row['station_code']):
            continue
        G.add_node(
            row['station_code'],
            name=row.get('station_name', ''),
            lat=row.get('latitude', 0.0),
            lon=row.get('longitude', 0.0),
            zone=row.get('zone', ''),
            loop_capacity=3,
            loop_length_m=750.0,
            is_junction=False,
        )

    unique_trains = schedules_df['train_number'].unique()
    edges_added   = 0

    for train_id in unique_trains:
        train_path = (
            schedules_df[schedules_df['train_number'] == train_id]
            .sort_values('sequence_number')
        )
        stops = train_path['station_code'].tolist()

        for i in range(len(stops) - 1):
            u, v = stops[i], stops[i + 1]
            if G.has_node(u) and G.has_node(v) and u != v:
                if not G.has_edge(u, v):
                    G.add_edge(
                        u, v,
                        distance_km=25.0,
                        max_speed_kmh=110.0,
                        num_tracks=1,
                        kavach_enabled=False,
                        signaling="Absolute_Block",
                    )
                    edges_added += 1

    print(f"Graph built: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges ({edges_added} new)")
    return G


def enrich_graph_with_osm(G: nx.DiGraph, osm_data: dict) -> nx.DiGraph:
    """Enriches graph node positions with OSM coordinate data."""
    node_coords = {}
    for el in osm_data.get('elements', []):
        if el['type'] == 'node' and 'tags' in el:
            tags = el['tags']
            ref  = tags.get('ref', tags.get('name', ''))
            if ref:
                node_coords[ref] = (el.get('lat'), el.get('lon'))

    updated = 0
    for code, (lat, lon) in node_coords.items():
        if G.has_node(code) and lat and lon:
            G.nodes[code]['lat'] = lat
            G.nodes[code]['lon'] = lon
            updated += 1

    print(f"OSM enrichment: updated coordinates for {updated} nodes.")
    return G
```

### Discrete-Event Simulator (src/simulator.py)

```python
# src/simulator.py
import simpy
from dataclasses import dataclass, field
from typing import Dict, List

@dataclass
class Train:
    train_id:  str
    priority:  int
    speed_kmh: float
    length_m:  float = 420.0
    delay_minutes: float = 0.0

@dataclass
class SimulationResult:
    train_id:    str
    total_delay: float
    events:      List[dict] = field(default_factory=list)


def run_train_process(env, train, corridor_blocks, dispatch_decisions, results):
    """Simulates train movement through block sections using SimPy resource locking."""
    result = SimulationResult(train_id=train.train_id, total_delay=0.0)

    for block_name, block_resource in corridor_blocks.items():
        print(f"[{env.now:6.1f} min] {train.train_id} (P{train.priority}) approaching {block_name}")

        decision = dispatch_decisions.get((train.train_id, block_name))
        if decision == "HOLD":
            hold_time = 15.0
            train.delay_minutes += hold_time
            result.total_delay  += hold_time
            print(f"           HELD in loop at {block_name} for {hold_time} min")
            result.events.append({'block': block_name, 'action': 'HOLD', 'time': env.now})
            yield env.timeout(hold_time)

        request_time = env.now
        with block_resource.request(priority=train.priority) as req:
            yield req
            wait_time = env.now - request_time
            if wait_time > 0:
                train.delay_minutes += wait_time
                result.total_delay  += wait_time

            traversal_time = (25.0 / train.speed_kmh) * 60.0
            print(f"[{env.now:6.1f} min] {train.train_id} ENTERED  {block_name}")
            yield env.timeout(traversal_time)
            print(f"[{env.now:6.1f} min] {train.train_id} CLEARED  {block_name}")

    results.append(result)
    print(f"Train {train.train_id} finished. Total delay: {result.total_delay:.1f} min")


def simulate_corridor(dispatch_decisions: dict = None) -> List[SimulationResult]:
    """Runs a DES simulation of the Delhi-Ghaziabad corridor."""
    if dispatch_decisions is None:
        dispatch_decisions = {}

    env = simpy.Environment()
    corridor_blocks = {
        "Block_1_Delhi_Outer":     simpy.PriorityResource(env, capacity=1),
        "Station_Ghaziabad":       simpy.PriorityResource(env, capacity=1),
        "Block_2_Ghaziabad_Outer": simpy.PriorityResource(env, capacity=1),
    }

    trains = [
        Train(train_id="GOODS_501",       priority=5, speed_kmh=40.0,  length_m=700.0),
        Train(train_id="VANDE_BHARAT_12", priority=1, speed_kmh=120.0, length_m=420.0),
    ]

    results = []
    env.process(run_train_process(env, trains[0], corridor_blocks, dispatch_decisions, results))

    def delayed_start():
        yield env.timeout(5.0)
        env.process(run_train_process(env, trains[1], corridor_blocks, dispatch_decisions, results))

    env.process(delayed_start())
    env.run(until=240)
    return results
```

---

## 10. MILP Mathematical Formulation & Solver

### Objective Function

Minimize total weighted delay across all trains T and stations S:

```
min SUM over (i in T, j in S) of [ w_i * max(0, t_actual(i,j) - t_scheduled(i,j)) ]
```

Where w_i is the train priority weight:

| Train Type | Weight w_i |
|---|---|
| Vande Bharat / Rajdhani | 10 |
| Shatabdi / Mail Express | 5 |
| Passenger / MEMU | 3 |
| Freight | 1 |

### Constraints

**1. Safety Headway Constraint** - Two consecutive trains i and k on edge e must maintain minimum headway H:

```
t_entry(k,e) - t_entry(i,e) >= H - M * (1 - Y(i,k,e))
t_entry(i,e) - t_entry(k,e) >= H - M * Y(i,k,e)
```

where Y(i,k,e) in {0,1} indicates ordering and M is a big-M constant.

**2. Loop Capacity Constraint** - Station j cannot exceed available loops L_j:

```
SUM over (i in T) of IsHalted(i,j,t) <= L_j    for all t
```

**3. Platform Occupation Constraint** - Train i must depart before train k can occupy same platform:

```
t_dep(i,j) + epsilon <= t_arr(k,j)    if same platform
```

**4. Crew Duty Time Constraint** - Crew cannot exceed 10-hour continuous duty:

```
t_arr(i, j_end) - t_dep(i, j_start) <= 600 min
```

### OR-Tools CP-SAT Solver (src/optimizer.py)

```python
# src/optimizer.py
from ortools.sat.python import cp_model
from dataclasses import dataclass
from typing import List

@dataclass
class TrainSlot:
    train_id:        str
    priority_weight: int
    sched_entry:     int
    traverse_time:   int

def solve_train_dispatch(trains: List[TrainSlot], headway: int = 3) -> dict:
    """
    Solves the train dispatching sequence problem using OR-Tools CP-SAT.
    Returns optimal entry/exit times and sequencing decisions.
    """
    model   = cp_model.CpModel()
    horizon = 240

    arr_vars = {t.train_id: model.new_int_var(0, horizon, f'arr_{t.train_id}') for t in trains}
    dep_vars = {t.train_id: model.new_int_var(0, horizon, f'dep_{t.train_id}') for t in trains}
    dly_vars = {t.train_id: model.new_int_var(0, horizon, f'dly_{t.train_id}') for t in trains}

    for t in trains:
        model.add(dep_vars[t.train_id] == arr_vars[t.train_id] + t.traverse_time)
        model.add(arr_vars[t.train_id] >= t.sched_entry)
        model.add(dly_vars[t.train_id] >= arr_vars[t.train_id] - t.sched_entry)

    seq_vars = {}
    for i in range(len(trains)):
        for k in range(i + 1, len(trains)):
            ti = trains[i]
            tk = trains[k]
            y  = model.new_bool_var(f'seq_{ti.train_id}_before_{tk.train_id}')
            seq_vars[(ti.train_id, tk.train_id)] = y
            model.add(arr_vars[tk.train_id] >= dep_vars[ti.train_id] + headway).only_enforce_if(y)
            model.add(arr_vars[ti.train_id] >= dep_vars[tk.train_id] + headway).only_enforce_if(y.negated())

    model.minimize(
        sum(t.priority_weight * dly_vars[t.train_id] for t in trains)
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 30.0
    status = solver.solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        result = {
            'status': solver.status_name(status),
            'objective_value': solver.objective_value,
            'trains': {}
        }
        for t in trains:
            result['trains'][t.train_id] = {
                'optimal_entry': solver.value(arr_vars[t.train_id]),
                'optimal_exit':  solver.value(dep_vars[t.train_id]),
                'delay_minutes': solver.value(dly_vars[t.train_id]),
            }
        return result

    return {'status': 'INFEASIBLE', 'trains': {}}


if __name__ == "__main__":
    trains = [
        TrainSlot("GOODS_501",       priority_weight=1,  sched_entry=0,  traverse_time=30),
        TrainSlot("VANDE_BHARAT_12", priority_weight=10, sched_entry=5,  traverse_time=10),
        TrainSlot("MAIL_EXP_203",    priority_weight=5,  sched_entry=20, traverse_time=15),
    ]
    result = solve_train_dispatch(trains, headway=3)
    print(f"Status: {result['status']} | Weighted Delay: {result.get('objective_value', 'N/A')}")
    for tid, info in result.get('trains', {}).items():
        print(f"  {tid:25s} | Entry: {info['optimal_entry']:3d}m | Exit: {info['optimal_exit']:3d}m | Delay: {info['delay_minutes']:3d}m")
```

---

## 11. ML/AI Model Architecture

### Overview - Three-Layer Intelligence Stack

```
Layer 1: PREDICTIVE ANALYTICS (Supervised ML)
  What will happen?
  - XGBoost / LightGBM delay prediction model
  - Input: historical logs, weather, congestion, time-of-day

Layer 2: OPERATIONAL OPTIMIZATION (Mathematical Programming)
  What is the optimal sequence?
  - MILP / CP-SAT solver
  - Input: current network state + Layer 1 predictions

Layer 3: ADAPTIVE DECISION MAKING (Reinforcement Learning)
  How should the dispatcher adapt over time?
  - PPO / SAC RL agent
  - Environment: SimPy DES digital twin
```

### Layer 1: Delay Prediction Model (src/ml/delay_predictor.py)

**Input features:**

| Feature | Description |
|---|---|
| current_delay_min | Delay at last observed station (minutes) |
| priority_rank | Train priority (1=highest, 5=lowest) |
| section_congestion_index | Trains per hour on this section |
| hour_of_day | Hour (0-23) |
| day_of_week | Day index (0=Mon, 6=Sun) |
| freight_trains_in_loops | Count of freight trains halted in loop lines on section |
| weather_fog_flag | Binary: fog conditions (IR fog timetable active) |
| distance_to_destination_km | Remaining route distance |

**Model:** XGBoost Regressor (n_estimators=500, max_depth=6, learning_rate=0.05)  
**Target:** Arrival delay at next station (minutes)  
**Benchmark:** MAE < 5 minutes on held-out validation set

```python
# src/ml/delay_predictor.py
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error

class DelayPredictor:
    FEATURES = [
        'current_delay_min', 'priority_rank', 'section_congestion_index',
        'hour_of_day', 'day_of_week', 'freight_trains_in_loops',
        'weather_fog_flag', 'distance_to_destination_km',
    ]
    TARGET = 'arrival_delay_min'

    def __init__(self):
        self.model = xgb.XGBRegressor(
            n_estimators=500, max_depth=6, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8, random_state=42,
        )

    def train(self, df: pd.DataFrame):
        X = df[self.FEATURES]
        y = df[self.TARGET]
        X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.2, random_state=42)
        self.model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=50)
        preds = self.model.predict(X_val)
        print(f"Validation MAE: {mean_absolute_error(y_val, preds):.2f} minutes")

    def predict(self, state: dict) -> float:
        df = pd.DataFrame([state])[self.FEATURES]
        return float(self.model.predict(df)[0])
```

### Layer 3: Reinforcement Learning Dispatcher (src/ml/rl_dispatcher.py)

**RL Formulation:**

| Component | Definition |
|---|---|
| **Environment** | SimPy DES digital twin |
| **State space** | [train_positions, delays, loop_occupancy, section_congestion] |
| **Action space** | Per train at each block: {PROCEED, HOLD_5, HOLD_10, HOLD_15} |
| **Reward** | -SUM(w_i * delay_i) - alpha * safety_violations |
| **Algorithm** | PPO (Proximal Policy Optimization) via Stable-Baselines3 |

```python
# src/ml/rl_dispatcher.py
import gymnasium as gym
import numpy as np
from stable_baselines3 import PPO
from src.simulator import simulate_corridor

class RailwayDispatchEnv(gym.Env):
    """OpenAI Gymnasium environment wrapping the SimPy DES simulator."""
    N_TRAINS    = 5
    N_BLOCKS    = 3
    HOLD_OPTIONS = [0, 5, 10, 15]

    def __init__(self):
        super().__init__()
        obs_dim = self.N_TRAINS + self.N_BLOCKS
        self.observation_space = gym.spaces.Box(
            low=0.0, high=300.0, shape=(obs_dim,), dtype=np.float32
        )
        self.action_space = gym.spaces.MultiDiscrete(
            [len(self.HOLD_OPTIONS)] * (self.N_TRAINS * self.N_BLOCKS)
        )
        self.state = np.zeros(obs_dim, dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.state = np.zeros(self.observation_space.shape, dtype=np.float32)
        return self.state, {}

    def step(self, action):
        dispatch_decisions = {}
        for i, act_idx in enumerate(action):
            hold_min = self.HOLD_OPTIONS[act_idx]
            if hold_min > 0:
                train_id   = f"TRAIN_{i % self.N_TRAINS}"
                block_name = f"BLOCK_{i // self.N_TRAINS}"
                dispatch_decisions[(train_id, block_name)] = f"HOLD_{hold_min}"

        results    = simulate_corridor(dispatch_decisions)
        WEIGHTS    = {1: 10, 2: 5, 3: 3, 5: 1}
        total_pen  = sum(WEIGHTS.get(1, 1) * r.total_delay for r in results)
        reward     = -total_pen / 100.0
        return self.state, reward, True, False, {'total_penalty': total_pen}


def train_rl_agent(timesteps: int = 100_000):
    env   = RailwayDispatchEnv()
    model = PPO("MlpPolicy", env, verbose=1, learning_rate=3e-4, n_steps=2048)
    model.learn(total_timesteps=timesteps)
    model.save("models/rl_dispatcher_ppo")
    print("RL agent saved to models/rl_dispatcher_ppo")
    return model
```

---

## 12. Project File Structure & Codebase Layout

```
RailSystem/
├── MASTER_BLUEPRINT.md              <- This document
│
├── data/
│   ├── railways.db                  <- SQLite database
│   ├── raw/
│   │   ├── stations.json            <- DataMeet station GeoJSON
│   │   ├── schedules.json           <- DataMeet train schedules
│   │   └── osm_delhi_kanpur.json    <- OSM track geometry
│   └── processed/
│       ├── stations.csv
│       ├── schedules_clean.csv
│       └── delay_logs.csv           <- Historical delay data
│
├── schemas/
│   ├── station_node.json
│   ├── track_edge.json
│   ├── schedule_event.json
│   └── delay_event.json
│
├── src/
│   ├── __init__.py
│   ├── ingest_data.py               <- Multi-source data ingestion
│   ├── build_graph.py               <- NetworkX railway graph
│   ├── simulator.py                 <- SimPy DES engine
│   ├── optimizer.py                 <- OR-Tools MILP solver
│   └── ml/
│       ├── __init__.py
│       ├── delay_predictor.py       <- XGBoost delay prediction
│       ├── rl_dispatcher.py         <- Stable-Baselines3 RL agent
│       └── feature_engineering.py  <- Feature pipelines
│
├── models/
│   ├── delay_predictor_xgb.json
│   └── rl_dispatcher_ppo.zip
│
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_graph_visualization.ipynb
│   ├── 03_simulation_analysis.ipynb
│   └── 04_ml_training.ipynb
│
├── tests/
│   ├── test_ingestion.py
│   ├── test_graph.py
│   ├── test_simulator.py
│   └── test_optimizer.py
│
├── requirements.txt
└── README.md
```

### requirements.txt

```
requests>=2.31.0
pandas>=2.0.0
networkx>=3.1
simpy>=4.1.1
ortools>=9.7.0
xgboost>=2.0.0
scikit-learn>=1.3.0
stable-baselines3>=2.0.0
gymnasium>=0.29.0
matplotlib>=3.7.0
folium>=0.14.0
sqlite3
tqdm>=4.65.0
```

---

## 13. Architecture Comparison Matrix

| Dimension | Current Human System | AI/ML Optimization Engine |
|---|---|---|
| **Dispatch Mechanism** | Human SCOR via telephone + manual CTC | CP-SAT MILP + DES + RL Agent |
| **Decision Scope** | 100-200 km divisional section | End-to-end corridor (multi-division) |
| **Inter-Divisional Handoff** | Manual phone negotiations; delay dumping | Automated slot reservations across boundary nodes |
| **Freight Strategy** | Uncoordinated loop holds (6-14 hrs) | Mathematically slotted insertion into express gaps |
| **Primary Tools** | COA, FOIS, ICMS, BDMS, RTIS | Python: DataMeet, OSM, SimPy, NetworkX, OR-Tools, XGBoost, SB3 |
| **Rule Integration** | Human memory of WTT, G&SR, Block Manual | Hard constraints encoded in optimizer matrices |
| **Scalability** | Linear with humans (costly) | Scales computationally |
| **Cognitive Load** | Severe under multi-incident scenarios | No cognitive limit |
| **Delay Impact** | Human-limited; cascades common | 15-35% reduction (IIT Bombay, IIT KGP, RITES) |
| **Adaptability** | Manual heuristic updates | RL agent improves with data continuously |

---

## 14. Development Roadmap

### Phase 1: Data Foundation (Weeks 1-2)
- [ ] Run ingest_data.py - populate data/railways.db
- [ ] Validate station + schedule data against IRCTC timetable
- [ ] Download Kaggle delay logs - create delay_logs.csv
- [ ] Fetch OSM track geometry for Delhi-Kanpur corridor

### Phase 2: Graph & Simulation (Weeks 3-4)
- [ ] Build NetworkX graph - visualize in 02_graph_visualization.ipynb
- [ ] Run simulator.py on 3-train corridor scenario
- [ ] Validate SimPy block-locking logic against WTT rules
- [ ] Stress test: simulate 20+ trains concurrently

### Phase 3: MILP Optimization (Weeks 5-6)
- [ ] Run optimizer.py on corridor - compare vs. baseline simulation
- [ ] Extend to multi-station corridor (NDLS-CNB: 8 intermediate stations)
- [ ] Encode PSR (Permanent Speed Restriction) constraints
- [ ] Benchmark: weighted delay score vs. greedy heuristic

### Phase 4: ML Models (Weeks 7-9)
- [ ] Feature engineer delay logs - train DelayPredictor (XGBoost)
- [ ] Achieve MAE < 5 minutes on validation set
- [ ] Integrate predictions as soft constraints into optimizer
- [ ] Train RL dispatcher on DES environment (100k timesteps)
- [ ] Evaluate RL vs. MILP vs. human baseline

### Phase 5: Integration & Visualization (Weeks 10-12)
- [ ] Build dashboard: real-time control chart (distance vs. time plot)
- [ ] Connect prediction -> optimizer -> simulator in single pipeline
- [ ] Export dispatch recommendations as structured JSON
- [ ] Document API for potential COA DSS integration

---

## References & Academic Sources

| Paper / Source | Institution | Key Finding |
|---|---|---|
| Train rescheduling with MILP | IIT Bombay | 18-25% delay reduction on Mumbai suburban |
| Freight optimization on IR network | IIT Kharagpur | 30-35% freight dwell time reduction |
| Real-time dispatching using CP | RITES Ltd. | 15-20% capacity recovery on Howrah-Delhi corridor |
| Mixed-traffic railway scheduling | TU Delft | Headway constraint modeling best practices |
| Lusby et al. (2011) | Operations Research | Railway track allocation problem survey |
| Cacchiani & Toth (2012) | European J. of OR | Nominal and robust train timetabling survey |
| D'Ariano et al. (2007) | OR Spectrum | Alternative graph model for real-time train scheduling |

---

*This document is the single source of truth for the Indian Railways AI Optimization project.*
*Update this file whenever new data sources, model architectures, or findings are added.*
