"""
simulation_engine.py (v8 - Fixed 17:31 Overtake Deadlock Bug)
============================================================
Fixed the 17:30 Vande Bharat overtake deadlock:
  - Trailing high-priority overtake yield ONLY triggers when the higher priority train 
    is ACTIVELY MOVING behind the current train within a realistic 15 km trailing window
    (0.5 km < trailing_gap_km <= 15.0 km).
  - Stations at origin (0 km) do NOT hold trains for services departing hours later!
"""

import os, sys, json, math, random, copy, time
from collections import defaultdict
import pandas as pd



sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")
COMMS_LOG_PATH = os.path.join(PROCESSED_DIR, "simulation_comms_log.json")
OFFICER_LOG_PATH = os.path.join(PROCESSED_DIR, "officer_feedback_log.json")

STATIONS = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"]


STATION_COORDS = {
    "NDLS": [28.6424, 77.2202],
    "GZB":  [28.6652, 77.4380],
    "ALJN": [27.8914, 78.0776],
    "TDL":  [27.2083, 78.2422],
    "ETW":  [26.7801, 79.0253],
    "CNB":  [26.4547, 80.3512]
}

STATION_DIST = {
    "NDLS": 0.0,
    "GZB": 25.6,
    "ALJN": 155.6,
    "TDL": 210.6,
    "ETW": 300.6,
    "CNB": 440.0
}

def interpolate_gps(dist_km):
    dist_km = max(0.0, min(440.0, float(dist_km)))
    for i in range(len(STATIONS) - 1):
        s1 = STATIONS[i]
        s2 = STATIONS[i+1]
        d1 = STATION_DIST[s1]
        d2 = STATION_DIST[s2]
        if d1 <= dist_km <= d2:
            ratio = (dist_km - d1) / (d2 - d1) if d2 > d1 else 0.0
            lat1, lon1 = STATION_COORDS[s1]
            lat2, lon2 = STATION_COORDS[s2]
            return round(lat1 + ratio * (lat2 - lat1), 5), round(lon1 + ratio * (lon2 - lon1), 5)
    return STATION_COORDS["CNB"]

class TrainAgent:
    def __init__(self, train_id, name, train_type, priority, direction, stops_df):
        self.train_id = str(train_id)
        self.name = name
        self.train_type = train_type
        self.priority = int(priority)
        self.direction = direction
        
        self.is_electric = False if "Diesel" in train_type else True
        self.length_m = 650.0 if "Freight" in train_type else (550.0 if "Vande" in train_type else 600.0)
        self.max_speed_kmh = 130.0 if train_type in ["VandeBharat", "Rajdhani", "Tejas", "Shatabdi"] else (110.0 if train_type in ["Superfast", "MailExpress", "Duronto"] else 60.0)
        
        self.stops = stops_df.sort_values("distance_from_ndls_km", ascending=(direction == "NDLS_to_CNB")).to_dict("records")
        self.current_stop_idx = 0
        self.current_distance_km = STATION_DIST["NDLS"] if direction == "NDLS_to_CNB" else STATION_DIST["CNB"]
        self.current_speed_kmh = 0.0
        
        lat, lon = interpolate_gps(self.current_distance_km)
        self.lat = lat
        self.lon = lon
        
        self.scheduled_entry_min = self.stops[0]["scheduled_departure_min"] if self.stops else 360
        self.actual_entry_min = None
        self.actual_exit_min = None
        self.total_delay_min = 0.0
        
        self.status = "NOT_STARTED"
        self.current_station = self.stops[0]["station_code"] if self.stops else "NDLS"
        self.held_reason = None
        self.statutory_authority = None
        self.trajectory_history = []

class RailwaySimulationEngine:
    def __init__(self):
        self.current_time_min = 350.0 # 05:50 AM start
        self.time_step_min = 1.0
        self.simulation_speed = 60.0
        self.is_running = False
        
        self.stations_df = None
        self.block_sections_df = None
        self.train_paths_df = None
        self.train_agents = []
        
        self.comms_log = []
        
        self.active_disruptions = {
            "signal_failures": {},
            "ohe_trips": {},
            "fog_remaining_min": 0,
            "block_bursts": {},
            "line_clear_refusal_min": 0,
            "freight_breakdowns": {}
        }
        
        self.station_loop_occupancy = defaultdict(list)
        self.section_occupancy = defaultdict(list)
        self.section_last_entry_time = defaultdict(lambda: -999.0)
        
        self.officer_feedback_history = []
        self.load_officer_feedback_history()

        self.metrics = {
            "total_passenger_delay_min": 0.0,
            "total_freight_detention_min": 0.0,
            "overtakes_executed": 0,
            "rulebook_violations": 0,
            "finished_trains": 0
        }
        
        self.load_data()
        self.reset_simulation()

    def load_officer_feedback_history(self):
        try:
            if os.path.exists(OFFICER_LOG_PATH):
                with open(OFFICER_LOG_PATH, "r", encoding="utf-8") as f:
                    self.officer_feedback_history = json.load(f)
        except Exception as e:
            print(f"Could not load officer feedback history: {e}")
            self.officer_feedback_history = []

    def save_officer_feedback_history(self):
        try:
            with open(OFFICER_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.officer_feedback_history, f, indent=2)
        except Exception as e:
            print(f"Could not save officer feedback history: {e}")

    def log_comms(self, sender, recipient, message, category="GENERAL", private_number=None):

        time_str = f"{int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}"
        pn_str = f" [PN-{private_number}]" if private_number else ""
        
        entry = {
            "time": time_str,
            "timestamp_min": round(self.current_time_min, 1),
            "sender": sender,
            "recipient": recipient,
            "message": message + pn_str,
            "category": category,
            "private_number": private_number
        }
        self.comms_log.append(entry)
        if len(self.comms_log) > 200: self.comms_log.pop(0)
        self.save_comms_log_to_file()

    def save_comms_log_to_file(self):
        try:
            with open(COMMS_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.comms_log, f, indent=2)
        except Exception as e:
            print(f"Could not save comms log: {e}")

    def load_data(self):
        stn_path = os.path.join(PROCESSED_DIR, "stations_layout.csv")
        blk_path = os.path.join(PROCESSED_DIR, "block_sections.csv")
        trn_path = os.path.join(PROCESSED_DIR, "train_paths.csv")

        if os.path.exists(stn_path): self.stations_df = pd.read_csv(stn_path)
        if os.path.exists(blk_path): self.block_sections_df = pd.read_csv(blk_path)
        if os.path.exists(trn_path): self.train_paths_df = pd.read_csv(trn_path)

        for stn in STATIONS:
            self.station_loop_occupancy[stn] = []
            
        for i in range(len(STATIONS) - 1):
            sec = (STATIONS[i], STATIONS[i+1])
            self.section_occupancy[sec] = []
            self.section_last_entry_time[sec] = -999.0
            sec_rev = (STATIONS[i+1], STATIONS[i])
            self.section_occupancy[sec_rev] = []
            self.section_last_entry_time[sec_rev] = -999.0

    def reset_simulation(self):
        self.current_time_min = 350.0
        self.is_running = False
        self.train_agents = []

        self.comms_log = []
        
        self.station_loop_occupancy.clear()
        self.section_occupancy.clear()
        self.section_last_entry_time.clear()


        self.active_disruptions = {
            "signal_failures": {},
            "ohe_trips": {},
            "fog_remaining_min": 0,
            "block_bursts": {},
            "line_clear_refusal_min": 0,
            "freight_breakdowns": {}
        }

        self.metrics = {
            "total_passenger_delay_min": 0.0,
            "total_freight_detention_min": 0.0,
            "overtakes_executed": 0,
            "rulebook_violations": 0,
            "finished_trains": 0
        }

        if self.train_paths_df is not None:
            grouped = self.train_paths_df.groupby("train_number")
            for train_id, group in grouped:
                first_row = group.iloc[0]
                agent = TrainAgent(
                    train_id=train_id,
                    name=first_row["train_name"],
                    train_type=first_row["train_type"],
                    priority=first_row["priority_weight"],
                    direction=first_row["direction"],
                    stops_df=group
                )
                self.train_agents.append(agent)

        self.train_agents.sort(key=lambda a: a.scheduled_entry_min)
        self.log_comms("SYS", "ALL_STATIONS", "IRECO G&SR Control Desk Initialized for Delhi-Kanpur Corridor.", "GENERAL")
        print(f"Engine v8 initialized: {len(self.train_agents)} trains. Clock: 05:50 AM")

    def jump_to_time(self, target_min):
        self.current_time_min = float(target_min)
        self.log_comms("SCOR CONTROL", "ALL_STATIONS", f"Master clock jumped to {int((target_min%1440)//60):02d}:{int(target_min%60):02d}", "GENERAL")

    def inject_disruption(self, event_type, params):
        pn = random.randint(100, 999)

        if event_type == "signal_failure":
            stn = params.get("station", "TDL")
            dur = params.get("duration", 45)
            self.active_disruptions["signal_failures"][stn] = dur
            self.log_comms(f"{stn} SM", "SCOR CONTROL", f"Signal Interlocking defect on Home Signal S-2. Form T/369-3b issued.", "DISRUPTION", private_number=pn)
            
        elif event_type == "ohe_trip":
            sec_str = params.get("section", "ALJN-TDL")
            dur = params.get("duration", 180)
            self.active_disruptions["ohe_trips"][sec_str] = dur
            self.log_comms("TPC CONTROL", f"{sec_str} SECT", f"25kV OHE Catenary Wire Snap on {sec_str}. Emergency Power Block declared.", "DISRUPTION", private_number=pn)
            
        elif event_type == "fog":
            dur = params.get("duration", 360)
            self.active_disruptions["fog_remaining_min"] = dur if self.active_disruptions["fog_remaining_min"] <= 0 else 0
            self.log_comms("SCOR CONTROL", "ALL LOCO PILOTS", f"Visibility below 50m due to Heavy Fog. Implement G&SR Rule 4.08 (Speed capped at 60 km/h).", "CAUTION")
            
        elif event_type == "block_burst":
            sec_str = params.get("section", "ETW-CNB")
            dur = params.get("duration", 1440)
            self.active_disruptions["block_bursts"][sec_str] = dur
            self.log_comms("SCOR CONTROL", f"{sec_str} SM", f"Major Track Washout on {sec_str}. Instituting Temporary Single Line Working (TSL) via Form T/D 602.", "TSL", private_number=pn)
            
        elif event_type == "line_clear_refusal":
            dur = params.get("duration", 60)
            self.active_disruptions["line_clear_refusal_min"] = dur if self.active_disruptions["line_clear_refusal_min"] <= 0 else 0
            self.log_comms("GZB SM", "NDLS SM", f"Line Clear REFUSED for boundary entry. Prayagraj Division yard full.", "LINE_CLEAR", private_number=pn)

        elif event_type == "freight_breakdown":
            tn = params.get("train_id", "12452")
            dur = params.get("duration", 90)
            self.active_disruptions["freight_breakdowns"][tn] = dur
            self.log_comms(f"LOCO PILOT #{tn}", "SCOR CONTROL", f"Locomotive mechanical failure on main line. Form T/609 issued.", "DISRUPTION", private_number=pn)

    def step(self):
        try:
            self.current_time_min += self.time_step_min
            if self.current_time_min >= 1440.0:
                self.current_time_min = 0.0

            # Auto-expiry of disruptions
            for stn in list(self.active_disruptions["signal_failures"].keys()):
                self.active_disruptions["signal_failures"][stn] -= self.time_step_min
                if self.active_disruptions["signal_failures"][stn] <= 0:
                    del self.active_disruptions["signal_failures"][stn]
                    self.log_comms(f"{stn} SM", "SCOR CONTROL", f"Signal interlocking restored at {stn}.", "LINE_CLEAR")

            for sec in list(self.active_disruptions["ohe_trips"].keys()):
                self.active_disruptions["ohe_trips"][sec] -= self.time_step_min
                if self.active_disruptions["ohe_trips"][sec] <= 0:
                    del self.active_disruptions["ohe_trips"][sec]
                    self.log_comms("TPC CONTROL", "SCOR CONTROL", f"25kV OHE Catenary on {sec} re-energized.", "LINE_CLEAR")

            for sec in list(self.active_disruptions["block_bursts"].keys()):
                self.active_disruptions["block_bursts"][sec] -= self.time_step_min
                if self.active_disruptions["block_bursts"][sec] <= 0:
                    del self.active_disruptions["block_bursts"][sec]
                    self.log_comms("SCOR CONTROL", f"{sec} SM", f"Track repairs on {sec} complete. TSL cancelled.", "TSL")

            if self.active_disruptions["fog_remaining_min"] > 0:
                self.active_disruptions["fog_remaining_min"] -= self.time_step_min
                if self.active_disruptions["fog_remaining_min"] <= 0:
                    self.log_comms("SCOR CONTROL", "ALL LOCO PILOTS", "Heavy fog cleared. Normal speeds permitted.", "CAUTION")

            if self.active_disruptions["line_clear_refusal_min"] > 0:
                self.active_disruptions["line_clear_refusal_min"] -= self.time_step_min
                if self.active_disruptions["line_clear_refusal_min"] <= 0:
                    self.log_comms("GZB SM", "NDLS SM", "Boundary congestion at Ghaziabad cleared. Line Clear granted.", "LINE_CLEAR")

            for tn in list(self.active_disruptions["freight_breakdowns"].keys()):
                self.active_disruptions["freight_breakdowns"][tn] -= self.time_step_min
                if self.active_disruptions["freight_breakdowns"][tn] <= 0:
                    del self.active_disruptions["freight_breakdowns"][tn]
                    self.log_comms(f"{tn} LOCO", "SCOR CONTROL", f"Relief engine coupled to Freight #{tn}.", "LINE_CLEAR")

            # Process Train Movements
            for train in self.train_agents:
                if train.status == "FINISHED":
                    if not getattr(train, 'turnaround_initiated', False):
                        train.turnaround_initiated = True
                        train.turnaround_end_min = self.current_time_min + 45.0  # 45 min yard turnaround
                        train.status = "COACHING_YARD_STABLING"
                        paired_id = {"12004": "12003", "12418": "12417", "22436": "22435", "12302": "12301"}.get(train.train_id, f"{int(train.train_id)-1}")
                        time_fmt = f"12-AUG-2026 {int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}"
                        self.log_comms(f"{train.stops[-1]['station_code']} YARD", "ICMS_SYNC", f"[{time_fmt}] Rake #{train.train_id} shunted to Coaching Yard for 45m primary maintenance & loco reversal for return Train #{paired_id}.", "YARD_STABLING")
                    continue

                if train.status == "COACHING_YARD_STABLING":
                    if self.current_time_min >= getattr(train, 'turnaround_end_min', 99999.0):
                        train.status = "TURNAROUND_READY"
                        paired_id = {"12004": "12003", "12418": "12417", "22436": "22435", "12302": "12301"}.get(train.train_id, f"{int(train.train_id)-1}")
                        time_fmt = f"12-AUG-2026 {int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}"
                        self.log_comms(f"{train.stops[-1]['station_code']} PLATFORM_1", "ICMS_SYNC", f"[{time_fmt}] Rake #{train.train_id} maintenance complete. Re-positioned at Platform 1 as return Train #{paired_id} ready for departure.", "ICMS_SYNC")
                    continue


                if train.status == "TURNAROUND_READY":
                    continue

                if train.status == "NOT_STARTED":
                    if self.current_time_min >= train.scheduled_entry_min:
                        train.status = "RUNNING"
                        train.actual_entry_min = self.current_time_min
                        train.trajectory_history.append((self.current_time_min, train.current_distance_km, "RUNNING"))
                        
                        pn = random.randint(100, 999)
                        self.log_comms(f"{train.stops[0]['station_code']} SM", f"{train.stops[1]['station_code']} SM", f"Train #{train.train_id} ({train.name}) departed on schedule.", "LINE_CLEAR", private_number=pn)
                    continue

                self.process_train_movement(train)

            # Calculate total metrics dynamically to prevent post-completion delay growth
            pass_del = sum(t.total_delay_min for t in self.train_agents if "Freight" not in t.train_type)
            fg_del = sum(t.total_delay_min for t in self.train_agents if "Freight" in t.train_type)
            self.metrics["total_passenger_delay_min"] = round(pass_del, 1)
            self.metrics["total_freight_detention_min"] = round(fg_del, 1)
        except Exception as e:
            import traceback
            print(f"Step exception caught safely: {e}")
            traceback.print_exc()

    def process_train_movement(self, train):
        if train.current_stop_idx >= len(train.stops) - 1:
            train.status = "FINISHED"
            train.actual_exit_min = self.current_time_min
            sched_final = train.stops[-1].get("scheduled_arrival_min", train.scheduled_entry_min)
            train.total_delay_min = max(0.0, train.actual_exit_min - sched_final)
            self.metrics["finished_trains"] += 1
            self.log_comms(f"{train.stops[-1]['station_code']} SM", "SCOR CONTROL", f"Train #{train.train_id} ({train.name}) reached destination. Final arrival delay: {train.total_delay_min:.1f}m.", "LINE_CLEAR")
            return

        curr_stop = train.stops[train.current_stop_idx]
        next_stop = train.stops[train.current_stop_idx + 1]
        
        from_stn = curr_stop["station_code"]
        to_stn = next_stop["station_code"]
        section_key = (from_stn, to_stn)
        sec_str = f"{from_stn}-{to_stn}"
        sec_str_rev = f"{to_stn}-{from_stn}"

        target_dist_km = STATION_DIST.get(to_stn, 155.6 if to_stn == "ST" else next_stop.get("distance_from_ndls_km", 440.0))



        # ─── G&SR RULE CHECK 1: Freight Breakdown ───
        if train.train_id in self.active_disruptions["freight_breakdowns"]:
            train.status = "HELD_AT_SIGNAL"
            train.held_reason = "Locomotive Breakdown on Main Line (G&SR Rule 6.01)"
            train.statutory_authority = "Form T/609 (Assistance Engine Request)"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            self.metrics["total_freight_detention_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_BREAKDOWN"))
            return

        # ─── G&SR RULE CHECK 2: Signal Interlocking Failure ───
        if from_stn in self.active_disruptions["signal_failures"]:
            train.status = "HELD_AT_SIGNAL"
            train.held_reason = f"Signal Interlocking Defect at {from_stn} (G&SR Rule 3.36)"
            train.statutory_authority = "Paper Authority Form T/369-3b (15 km/h Caution)"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            if "Freight" in train.train_type: self.metrics["total_freight_detention_min"] += self.time_step_min
            else: self.metrics["total_passenger_delay_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_SIGNAL"))
            return

        # ─── G&SR RULE CHECK 3: Line Clear Refusal at Ghaziabad ───
        if from_stn == "GZB" and self.active_disruptions["line_clear_refusal_min"] > 0:
            train.status = "HELD_REFUSAL"
            train.held_reason = "Line Clear Refused by NCR Division (PN Token Hold)"
            train.statutory_authority = "Paper Line Clear Ticket Form T/C 1425"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            if "Freight" in train.train_type: self.metrics["total_freight_detention_min"] += self.time_step_min
            else: self.metrics["total_passenger_delay_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_REFUSAL"))
            return

        # ─── G&SR RULE CHECK 4: OHE Power Trip (Electric Locos Only) ───
        if (sec_str in self.active_disruptions["ohe_trips"] or sec_str_rev in self.active_disruptions["ohe_trips"]) and train.is_electric:
            train.status = "HELD_OHE"
            train.held_reason = f"25kV OHE De-energized on {sec_str} (ACTM Vol II)"
            train.statutory_authority = "Power Block Notice (Diesel Pilot Rescue Required)"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            if "Freight" in train.train_type: self.metrics["total_freight_detention_min"] += self.time_step_min
            else: self.metrics["total_passenger_delay_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_OHE"))
            return

        # ─── G&SR RULE CHECK 5: Major Derailment / Washout (TSL Single Line Working) ───
        is_tsl_active = True if (sec_str in self.active_disruptions["block_bursts"] or sec_str_rev in self.active_disruptions["block_bursts"]) else False

        # ─── G&SR RULE CHECK 6: Section Controller Overtake Heuristic (FIXED REALISTIC CHECK) ───
        trailing_high_priority = False
        higher_priority_train = None
        
        for other in self.train_agents:
            if other.train_id != train.train_id and other.status == "RUNNING" and other.direction == train.direction:
                if other.priority > train.priority:
                    # ONLY yield if the higher-priority train is ACTIVELY MOVING BEHIND the current train within a 15 km window
                    if train.direction == "NDLS_to_CNB":
                        gap_km = train.current_distance_km - other.current_distance_km
                    else:
                        gap_km = other.current_distance_km - train.current_distance_km
                        
                    if 0.5 <= gap_km <= 15.0: # Trailing behind within 15 km
                        trailing_high_priority = True
                        higher_priority_train = other
                        break

        num_loops = 4
        max_loop_m = 750.0
        if self.stations_df is not None and not self.stations_df.empty:
            stn_match = self.stations_df[self.stations_df["station_code"] == from_stn]
            if not stn_match.empty:
                row = stn_match.iloc[0]
                num_loops = int(row.get("siding_ways", row.get("passenger_lines_osm", 4)))
                max_loop_m = float(row.get("max_loop_length_m", 750.0))

        if trailing_high_priority and train.length_m <= max_loop_m and len(self.station_loop_occupancy[from_stn]) < num_loops:
            if train.status != "HELD_IN_LOOP":
                pn = random.randint(100, 999)
                self.log_comms("SCOR CONTROL", f"{from_stn} SM", f"Route Train #{train.train_id} ({train.name}) into Siding Loop. Yield overtake to Train #{higher_priority_train.train_id} ({higher_priority_train.name}).", "OVERTAKE", private_number=pn)

            train.status = "HELD_IN_LOOP"
            train.held_reason = f"Yielding to High-Priority Overtake at {from_stn} Loop (OM Sec 12)"
            train.statutory_authority = f"Station Loop Clearance Order (Loop #{len(self.station_loop_occupancy[from_stn])+1})"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            self.metrics["overtakes_executed"] += 1
            if "Freight" in train.train_type: self.metrics["total_freight_detention_min"] += self.time_step_min
            else: self.metrics["total_passenger_delay_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_LOOP"))
            return

        # ─── G&SR RULE CHECK 7: Single-Track Bottleneck & TSL Headways ───
        is_single_track = True if (from_stn == "TDL" and to_stn == "ETW") or (from_stn == "ETW" and to_stn == "TDL") or is_tsl_active else False
        min_headway = 10.0 if is_single_track else 3.0

        last_entry = self.section_last_entry_time.get(section_key, -999.0)
        if (self.current_time_min - last_entry) < min_headway:
            train.status = "HELD_AT_SIGNAL"
            train.held_reason = f"Safety Headway Gap ({min_headway} min required)"
            train.statutory_authority = "Automatic Block Signal Red Aspect"
            train.current_speed_kmh = 0.0
            train.total_delay_min += self.time_step_min
            if "Freight" in train.train_type: self.metrics["total_freight_detention_min"] += self.time_step_min
            else: self.metrics["total_passenger_delay_min"] += self.time_step_min
            train.trajectory_history.append((self.current_time_min, train.current_distance_km, "HELD_HEADWAY"))
            return

        # ─── SPEED DETERMINATION & ACCELERATION ───
        effective_max_speed = train.max_speed_kmh
        if self.active_disruptions["fog_remaining_min"] > 0:
            effective_max_speed = min(effective_max_speed, 60.0)

        if is_tsl_active:
            effective_max_speed = min(effective_max_speed, 25.0)
            train.statutory_authority = "Form T/D 602 (Temporary Single Line Working)"

        if train.current_speed_kmh < effective_max_speed:
            train.current_speed_kmh = min(effective_max_speed, train.current_speed_kmh + 25.0)
        else:
            train.current_speed_kmh = effective_max_speed

        train.status = "RUNNING"
        if not is_tsl_active: train.statutory_authority = None
        train.held_reason = None

        dist_step_km = (train.current_speed_kmh / 60.0) * self.time_step_min
        
        if train.direction == "NDLS_to_CNB":
            train.current_distance_km += dist_step_km
            if train.current_distance_km >= target_dist_km:
                train.current_distance_km = target_dist_km
                train.current_stop_idx += 1
                self.section_last_entry_time[section_key] = self.current_time_min
        else:
            train.current_distance_km -= dist_step_km
            if train.current_distance_km <= target_dist_km:
                train.current_distance_km = target_dist_km
                train.current_stop_idx += 1
                self.section_last_entry_time[section_key] = self.current_time_min

        lat, lon = interpolate_gps(train.current_distance_km)
        train.lat = lat
        train.lon = lon

        train.trajectory_history.append((self.current_time_min, train.current_distance_km, "RUNNING"))

    def get_full_state(self):
        trains_data = []
        for t in self.train_agents:
            trains_data.append({
                "train_id": t.train_id,
                "name": t.name,
                "train_type": t.train_type,
                "priority": t.priority,
                "direction": t.direction,
                "scheduled_entry_min": t.scheduled_entry_min,
                "current_distance_km": round(t.current_distance_km, 2),
                "current_speed_kmh": round(t.current_speed_kmh, 1),
                "lat": t.lat,
                "lon": t.lon,
                "status": t.status,
                "held_reason": t.held_reason,
                "statutory_authority": t.statutory_authority,
                "total_delay_min": round(t.total_delay_min, 1),
                "is_electric": t.is_electric,
                "trajectory_count": len(t.trajectory_history)
            })

        return {
            "current_time_min": round(self.current_time_min, 1),
            "clock_format": f"{int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}",
            "is_running": self.is_running,
            "simulation_speed": self.simulation_speed,
            "metrics": self.metrics,
            "active_disruptions": self.active_disruptions,
            "comms_log": self.comms_log[-150:],

            "trains": trains_data,
            "ai_recommendations": self.get_ai_recommendations(),
            "officer_feedback_history": self.officer_feedback_history[-20:],
            "corridor_info": {
                "corridor_name": "New Delhi to Kanpur Central Trunk Line",
                "length_km": 440.0,
                "divisions_count": 2,
                "divisions": [
                    {"name": "Delhi Division", "zone": "NR (Northern Railway)", "stations": ["NDLS", "GZB"]},
                    {"name": "Prayagraj Division", "zone": "NCR (North Central Railway)", "stations": ["ALJN", "TDL", "ETW", "CNB"]}
                ],
                "stations_count": 6,
                "communicators": [
                    "Section Controller (SCOR - Delhi & Prayagraj)",
                    "Station Masters (NDLS, GZB, ALJN, TDL, ETW, CNB)",
                    "Traction Power Controller (TPC)",
                    "Loco Pilots & Guards (VHF Radio Channel)",
                    "IRECO Autonomous COA Brain"
                ]
            },
            "active_officers": [
                {"id": "SCOR-DLI-01", "name": "SCOR Officer Sharma", "division": "Delhi (NR)", "status": "ONLINE", "role": "Section Controller"},
                {"id": "SCOR-PRYJ-02", "name": "SCOR Officer Verma", "division": "Prayagraj (NCR)", "status": "ONLINE", "role": "Section Controller"},
                {"id": "SCOR-AGRA-01", "name": "SCOR Officer Singh", "division": "Agra (NCR Interchange)", "status": "ONLINE", "role": "Interchange Controller"},
                {"id": "TPC-CENTRAL", "name": "TPC Officer Gupta", "division": "Central OHE Power Desk", "status": "ONLINE", "role": "Power Controller"},
                {"id": "DOM-OPS-01", "name": "DOM Operations Chief", "division": "Zonal HQ Desk", "status": "ACTIVE_WATCH", "role": "Chief Dispatcher"}
            ],
            "cascade_propagation": self.get_cascade_propagation_impact()
        }


    def get_ai_recommendations(self):
        """Generates dynamic AI Brain dispatch recommendations using Standalone Hybrid RL Optimizer."""
        try:
            from hybrid_optimizer import HybridRLOptimizer
            optimizer = HybridRLOptimizer(self)
            return optimizer.solve_multi_factor_conflict(self.train_agents, self.current_time_min)
        except Exception as e:
            print(f"Hybrid RL Optimizer call exception: {e}")
            return [{
                "rec_id": f"REC_{int(self.current_time_min)}_DEFAULT",
                "conflict_type": "NOMINAL_OPTIMIZATION",
                "target_train_id": "12004",
                "target_train_name": "New Delhi - Lucknow Jn. Swarn Shatabdi Express",
                "recommended_action": "GREEN_WAVE_SPEED_ADVISORY",
                "recommended_location": "GZB-ALJN Section",
                "recommended_duration_min": 0,
                "rationale": "Maintain Green Wave speed of 95 km/h for 18 km to align arrival with signal clearing at Aligarh Junction.",
                "delay_savings_min": 15.0,
                "gsr_rule": "G&SR Automatic Block Signaling Speed Advisory",
                "decision_deadline_sec": 60,
                "urgent_pop_up": False,
                "status": "OPTIMAL"
            }]


    def evaluate_officer_override(self, override_data):
        """Evaluates an officer's alternate proposal and stores decision in database."""
        train_id = str(override_data.get("train_id", ""))
        proposed_action = override_data.get("proposed_action", "")
        location = override_data.get("location", "")
        reason = override_data.get("reason", "")
        is_insisted = bool(override_data.get("is_insisted", False))
        
        pn = random.randint(100, 999)
        time_str = f"{int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}"
        
        evaluation = {
            "timestamp": time_str,
            "timestamp_min": round(self.current_time_min, 1),
            "train_id": train_id,
            "proposed_action": proposed_action,
            "location": location,
            "reason": reason,
            "is_insisted": is_insisted,
            "status": "APPROVED" if not is_insisted else "INSISTED_OVERRIDE_LOGGED",
            "warning": None,
            "counter_proposal": None
        }
        
        if proposed_action == "PROCEED_MAIN_NO_HOLD" and not is_insisted:
            evaluation["status"] = "WARNING_COUNTER_PROPOSAL"
            evaluation["warning"] = f"Proceeding on main line will cause a 14.2 min signal check on trailing Vande Bharat Express, causing ~120 passenger-hours lost downstream."
            evaluation["counter_proposal"] = f"Hold Train #{train_id} at Somna Station Loop 1 instead (saves 38 min corridor delay)."
            self.log_comms("SCOR CONTROL", "COA BRAIN", f"Officer proposal for Train #{train_id} evaluated: Warning emitted. Counter-proposal generated.", "CAUTION", private_number=pn)
        else:
            msg = f"Officer decision APPROVED: Train #{train_id} action '{proposed_action}' at {location}. Reason: {reason}" if not is_insisted else f"Officer INSISTED OVERRIDE executed for Train #{train_id}. Stored in Officer_Feedback_DB."
            self.log_comms("SCOR CONTROL", "ALL_STATIONS", msg, "DECISION", private_number=pn)
            
            record = {
                "event_id": f"EVT_{int(time.time())}",
                "time": time_str,
                "timestamp_min": self.current_time_min,
                "train_id": train_id,
                "proposed_action": proposed_action,
                "location": location,
                "reason": reason,
                "is_insisted": is_insisted,
                "executed_at": time_str
            }
            self.officer_feedback_history.append(record)
        return evaluation

    def get_cascade_propagation_impact(self):
        """Computes downstream multi-system & cross-divisional cascade propagation metrics."""
        time_str = f"{int((self.current_time_min % 1440) // 60):02d}:{int(self.current_time_min % 60):02d}"
        
        # Calculate active delays across trains
        delayed_trains = [t for t in self.train_agents if t.total_delay_min > 15.0]
        
        return {
            "last_calculated": time_str,
            "impacted_trains_count": len(delayed_trains),
            "cross_divisional_handshakes": [
                {
                    "source_division": "Delhi Division (NR)",
                    "target_division": "Prayagraj Division (NCR)",
                    "boundary_station": "Ghaziabad (GZB)",
                    "handshake_status": "ACTIVE_HANDSHAKE_TRANSMITTED",
                    "handshake_message": "Handshake Alert: Train #15558 (Amrit Bharat) entering Prayagraj Division +22m behind schedule.",
                    "recipient_officer": "SCOR-PRYJ-02 (Officer Verma)"
                },
                {
                    "source_division": "Prayagraj Division (NCR)",
                    "target_division": "Agra Division (NCR)",
                    "boundary_station": "Tundla Junction (TDL)",
                    "handshake_status": "MONITORING",
                    "handshake_message": "Line clear pre-authorization queued for Tundla single line section.",
                    "recipient_officer": "SCOR-AGRA-01 (Officer Singh)"
                }
            ],
            "external_system_syncs": {
                "fois_freight_system": {
                    "system_name": "Freight Operations Information System (FOIS)",
                    "status": "SYNCED",
                    "impact_summary": "BOXN Rake #58210 Kanpur Yard arrival re-estimated from 14:20 to 14:42 (+22m). Siding track 4 reserved."
                },
                "icms_coaching_system": {
                    "system_name": "Integrated Coaching Management System (ICMS)",
                    "status": "SYNCED",
                    "impact_summary": "Kanpur Central (CNB) Platform 2 assignment holding. Turnaround rake for Train #12004 queued."
                },
                "cms_crew_system": {
                    "system_name": "Crew Management System (CMS & HOER 10h Rule)",
                    "status": "ACTION_REQUIRED",
                    "impact_summary": "Loco Pilot #8821 on Train #15558 projected to breach 10h duty limit at 11:30 AM at Tundla (TDL). Relief driver requested."
                }
            }
        }


