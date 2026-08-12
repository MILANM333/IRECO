"""
build_2026_timetable.py
=======================
Parses railyatri_between_stations.json (containing 276 modern live trains)
and builds a clean, validated 2026 corridor timetable (train_paths.csv).

Corridor Stations & Distances (km from NDLS):
  NDLS: 0.0
  GZB:  25.6
  ALJN: 155.6
  TDL:  210.6
  ETW:  300.6
  CNB:  440.0
"""

import os, sys, json, math
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_JSON = os.path.join(BASE, "data", "raw", "railyatri_between_stations.json")
PROC_CSV = os.path.join(BASE, "data", "processed", "train_paths.csv")
PROC_CSV_2026 = os.path.join(BASE, "data", "processed", "train_paths_2026.csv")
MANIFEST_JSON = os.path.join(BASE, "data", "processed", "data_manifest.json")

STATIONS = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"]
STATION_NAMES = {
    "NDLS": "New Delhi",
    "GZB": "Ghaziabad",
    "ALJN": "Aligarh Junction",
    "TDL": "Tundla Junction",
    "ETW": "Etawah",
    "CNB": "Kanpur Central",
}
STATION_DIST = {
    "NDLS": 0.0,
    "GZB": 25.6,
    "ALJN": 155.6,
    "TDL": 210.6,
    "ETW": 300.6,
    "CNB": 440.0,
}

PRIORITY_MAP = {
    "VANDE BHARAT": 12,
    "VBEX": 12,
    "RAJDHANI": 10,
    "RAJ": 10,
    "TEJAS": 10,
    "SHATABDI": 8,
    "SHT": 8,
    "DURONTO": 8,
    "SUPERFAST": 5,
    "SUF": 5,
    "MAIL": 5,
    "EXPRESS": 5,
    "EXP": 5,
    "PASSENGER": 3,
    "MEMU": 3,
    "DEMU": 3,
    "FREIGHT": 1,
}

def get_priority(train_name: str, train_type: str) -> tuple[str, int]:
    combined = f"{train_name} {train_type}".upper()
    if "VANDE BHARAT" in combined or "VBEX" in combined:
        return "VandeBharat", 12
    if "RAJDHANI" in combined or "RAJ" in combined:
        return "Rajdhani", 10
    if "TEJAS" in combined:
        return "Tejas", 10
    if "SHATABDI" in combined or "SHT" in combined:
        return "Shatabdi", 8
    if "DURONTO" in combined:
        return "Duronto", 8
    if any(k in combined for k in ["SUPERFAST", "SUF", "GARIB RATH", "HUMSAFAR"]):
        return "Superfast", 5
    if any(k in combined for k in ["EXPRESS", "EXP", "MAIL"]):
        return "MailExpress", 5
    if any(k in combined for k in ["PASSENGER", "MEMU", "DEMU"]):
        return "Passenger", 3
    if "FREIGHT" in combined or "GOODS" in combined:
        return "Freight", 1
    return "MailExpress", 5

def parse_time_to_minutes(time_str, day_offset=0):
    if not time_str or time_str == "None":
        return None
    try:
        parts = str(time_str).split(":")
        hh = int(parts[0])
        mm = int(parts[1])
        return (hh * 60 + mm) + (day_offset * 1440)
    except Exception:
        return None

def main():
    print("=" * 60)
    print(" Parsing RailYatri 2026 Live Train Data into train_paths.csv")
    print("=" * 60)

    if not os.path.exists(RAW_JSON):
        print(f"Error: Raw JSON file not found at {RAW_JSON}")
        return

    with open(RAW_JSON, encoding="utf-8") as f:
        raw_data = json.load(f)

    # Collect all observations per train
    train_obs = {} # train_number -> list of obs dicts

    for pair, content in raw_data.items():
        train_list = content.get("trains", []) + content.get("alternates", [])
        for t in train_list:
            tn = str(t.get("train_number", "")).strip()
            if not tn:
                continue
            if tn not in train_obs:
                train_obs[tn] = []
            train_obs[tn].append(t)

    print(f"Found {len(train_obs)} unique trains in raw data.")

    processed_rows = []

    for tn, obs_list in train_obs.items():
        main_obs = obs_list[0]
        train_name = main_obs.get("train_name", f"Train {tn}")
        raw_type = main_obs.get("train_type", "")
        train_type, priority_weight = get_priority(train_name, raw_type)
        run_days = main_obs.get("run_days", ["Daily"])
        run_days_str = ",".join(run_days) if isinstance(run_days, list) else str(run_days)

        # Build station timing map for this train
        station_times = {} # stn_code -> {'arr': min, 'dep': min}

        for obs in obs_list:
            from_stn = str(obs.get("from", obs.get("from_code", ""))).upper()
            to_stn = str(obs.get("to", obs.get("to_code", ""))).upper()

            from_std = obs.get("from_std")
            from_sta = obs.get("from_sta") or from_std
            from_day = int(obs.get("from_day", 0))

            to_sta = obs.get("to_sta")
            to_std = obs.get("to_std") or to_sta
            to_day = int(obs.get("to_day", 0))

            arr_min_from = parse_time_to_minutes(from_sta, from_day)
            dep_min_from = parse_time_to_minutes(from_std, from_day)
            if from_stn in STATIONS:
                if from_stn not in station_times:
                    station_times[from_stn] = {}
                if dep_min_from is not None:
                    station_times[from_stn]['dep'] = dep_min_from
                if arr_min_from is not None:
                    station_times[from_stn]['arr'] = arr_min_from

            arr_min_to = parse_time_to_minutes(to_sta, to_day)
            dep_min_to = parse_time_to_minutes(to_std, to_day)
            if to_stn in STATIONS:
                if to_stn not in station_times:
                    station_times[to_stn] = {}
                if arr_min_to is not None:
                    station_times[to_stn]['arr'] = arr_min_to
                if dep_min_to is not None:
                    station_times[to_stn]['dep'] = dep_min_to

        # Determine corridor direction
        known_stns = [s for s in STATIONS if s in station_times]
        if len(known_stns) < 2:
            # Skip trains that don't traverse at least 2 corridor stations
            continue

        # Sort known stations by distance from NDLS
        known_stns.sort(key=lambda s: STATION_DIST[s])

        first_stn = known_stns[0]
        last_stn = known_stns[-1]

        t_first = station_times[first_stn].get('dep') or station_times[first_stn].get('arr')
        t_last = station_times[last_stn].get('arr') or station_times[last_stn].get('dep')

        if t_first is None or t_last is None:
            continue

        # Check direction
        if t_first <= t_last:
            direction = "NDLS_to_CNB"
            corridor_stns = [s for s in STATIONS if STATION_DIST[s] >= STATION_DIST[first_stn] and STATION_DIST[s] <= STATION_DIST[last_stn]]
        else:
            direction = "CNB_to_NDLS"
            # Reverse order
            rev_stations = list(reversed(STATIONS))
            corridor_stns = [s for s in rev_stations if STATION_DIST[s] <= STATION_DIST[first_stn] and STATION_DIST[s] >= STATION_DIST[last_stn]]

        dist_start = STATION_DIST[first_stn]
        dist_end = STATION_DIST[last_stn]
        total_dist = abs(dist_end - dist_start)
        total_time = abs(t_last - t_first)

        if total_dist == 0 or total_time == 0:
            continue

        avg_speed = (total_dist / (total_time / 60.0)) # km/h

        # Generate sequence along corridor_stns
        for seq_idx, stn in enumerate(corridor_stns, start=1):
            stn_dist = STATION_DIST[stn]
            rel_dist = abs(stn_dist - dist_start)

            if stn in station_times and station_times[stn].get('arr') is not None:
                arr_m = station_times[stn]['arr']
                dep_m = station_times[stn].get('dep', arr_m + 2)
            else:
                # Interpolate based on distance ratio
                ratio = rel_dist / total_dist
                if direction == "NDLS_to_CNB":
                    arr_m = round(t_first + ratio * total_time)
                else:
                    arr_m = round(t_first - ratio * total_time)
                dep_m = arr_m + 2 # 2-minute default halt/pass margin

            processed_rows.append({
                "train_number": tn,
                "train_name": train_name,
                "train_type": train_type,
                "priority_weight": priority_weight,
                "direction": direction,
                "station_code": stn,
                "station_name": STATION_NAMES[stn],
                "distance_from_ndls_km": stn_dist,
                "scheduled_arrival_min": int(arr_m),
                "scheduled_departure_min": int(dep_m),
                "sequence_number": seq_idx,
                "run_days": run_days_str,
                "data_source": "RailYatri-2026-Live",
            })

    df = pd.DataFrame(processed_rows)
    print(f"\nExtracted {len(df)} stop rows across {df['train_number'].nunique()} corridor-traversing trains.")

    # Save to processed CSVs
    df.to_csv(PROC_CSV, index=False)
    df.to_csv(PROC_CSV_2026, index=False)
    print(f"Saved primary dataset to: {PROC_CSV}")
    print(f"Saved 2026 backup dataset to: {PROC_CSV_2026}")

    # Display Train Type distribution
    print("\n=== Train Type Distribution (2026 Live Dataset) ===")
    train_summary = df.drop_duplicates(subset=["train_number"])
    print(train_summary["train_type"].value_counts().to_string())

    # Update Data Manifest
    manifest_data = {
        "dataset_name": "Indian Railways Delhi-Kanpur Corridor 2026 Live Schedule",
        "last_updated": "2026-08-10",
        "total_trains": int(df['train_number'].nunique()),
        "total_rows": int(len(df)),
        "corridor_stations": STATIONS,
        "train_types": train_summary["train_type"].value_counts().to_dict(),
        "source": "RailYatri Live API (PriceHop Stealth Intercept)",
        "files": {
            "primary_schedules": PROC_CSV,
            "backup_2026_schedules": PROC_CSV_2026,
            "stations_layout": os.path.join(BASE, "data", "processed", "stations_layout.csv"),
            "historical_delays": os.path.join(BASE, "data", "processed", "historical_delays.csv"),
        }
    }
    with open(MANIFEST_JSON, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2)

    print(f"\nManifest updated at {MANIFEST_JSON}")
    print("=" * 60)

if __name__ == "__main__":
    main()
