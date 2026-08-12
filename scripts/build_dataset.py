"""
build_dataset.py
================
Uses the discovered RailYatri API to pull full corridor train data.
Real endpoint: trainticketapi.railyatri.in/api/trains-between-station-with-sa.json
Key field:     d["train_between_stations"] -> list of trains
Also fetches full schedule per train from a second API.
"""
import sys, json, re, os, requests, time, random
import pandas as pd
sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW  = os.path.join(BASE,"data","raw"); os.makedirs(RAW, exist_ok=True)
PROC = os.path.join(BASE,"data","processed"); os.makedirs(PROC, exist_ok=True)

CORRIDOR = ["NDLS","GZB","ALJN","TDL","ETW","CNB"]
DIST     = {"NDLS":0.0,"GZB":25.6,"ALJN":155.6,"TDL":210.6,"ETW":300.6,"CNB":440.0}
NAMES    = {"NDLS":"New Delhi","GZB":"Ghaziabad","ALJN":"Aligarh Junction",
            "TDL":"Tundla Junction","ETW":"Etawah","CNB":"Kanpur Central"}
PRI      = {"RAJDHANI":10,"TEJAS":10,"SHATABDI":8,"DURONTO":8,
            "SUPERFAST":5,"PASSENGER":3,"MEMU":3,"DEMU":3,"FREIGHT":1}

def detect_priority(name):
    nu = (name or "").upper()
    for kw, w in PRI.items():
        if kw in nu: return kw.title(), w
    if any(k in nu for k in ["EXP","EXPRESS","MAIL"]): return "Superfast", 5
    return "Passenger", 3

def to_min(v):
    if v is None or str(v).strip() in ("None","--","null","","00:00"): return None
    s = str(v).strip()
    if ":" in s:
        try: p=s.split(":"); return int(p[0])*60+int(p[1])
        except: return None
    try: return int(float(s))
    except: return None

# Real API endpoint discovered via Playwright interception
RY_API = "https://trainticketapi.railyatri.in/api/trains-between-station-with-sa.json"
SCHEDULE_API = "https://trainticketapi.railyatri.in/api/train-schedule.json"

H = {
    "User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept":"application/json, text/plain, */*",
    "Accept-Language":"en-IN,en;q=0.9",
    "Referer":"https://www.railyatri.in/",
    "Origin":"https://www.railyatri.in",
    "Sec-Fetch-Site":"same-site",
    "Sec-Fetch-Mode":"cors",
    "Sec-Fetch-Dest":"empty",
    "Sec-Ch-Ua":'"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
    "Sec-Ch-Ua-Mobile":"?0",
    "Sec-Ch-Ua-Platform":'"Windows"',
}

# Corridor pair definitions  (use exact params from intercepted URL)
TODAY = "9-8-2026"
PAIRS = [
    ("NDLS","NEW DELHI",       "CNB","KANPUR CENTRAL"),
    ("CNB", "KANPUR CENTRAL",  "NDLS","NEW DELHI"),
    ("NDLS","NEW DELHI",       "ALJN","ALIGARH JN"),
    ("NDLS","NEW DELHI",       "GZB","GHAZIABAD"),
    ("GZB", "GHAZIABAD",       "CNB","KANPUR CENTRAL"),
]

def fetch_trains_between(src, src_name, dst, dst_name):
    params = {
        "from": src, "to": dst,
        "dateOfJourney": f"{TODAY} ",
        "action": "train_between_station",
        "controller": "train_ticket_tbs",
        "device_type_id": "6",
        "from_code": src, "from_name": src_name,
        "journey_date": TODAY,
        "journey_quota": "GN",
        "to_code": dst, "to_name": dst_name,
        "authentication_token": "",
        "v_code": "null",
        "user_id": "-178616580",
        "temp_user_id": "-178616580",
    }
    time.sleep(random.uniform(0.5, 1.2))
    r = requests.get(RY_API, params=params, headers=H, timeout=20)
    if r.status_code == 200:
        d = r.json()
        if d.get("success"):
            trains = d.get("train_between_stations", [])
            alts   = d.get("alternate_trains", [])
            return trains, alts
    return [], []

def fetch_schedule(train_number):
    """Get full station list for a train."""
    params = {
        "train_number": train_number,
        "device_type_id": "6",
    }
    time.sleep(random.uniform(0.3, 0.7))
    try:
        r = requests.get(SCHEDULE_API, params=params, headers=H, timeout=15)
        if r.status_code == 200 and "json" in r.headers.get("Content-Type",""):
            d = r.json()
            return d
    except:
        pass
    return None

# ─── PHASE 1: Fetch all between-station trains ───
print("=== PHASE 1: Fetch all corridor trains ===")
all_trains = {}  # train_number -> train dict
pair_data  = {}

for src, src_name, dst, dst_name in PAIRS:
    print(f"\nFetching {src}->{dst}...")
    trains, alts = fetch_trains_between(src, src_name, dst, dst_name)
    pair_key = f"{src}->{dst}"
    pair_data[pair_key] = {"trains": trains, "alternates": alts}
    for t in trains + alts:
        tn = str(t.get("train_number",""))
        if tn and tn not in all_trains:
            all_trains[tn] = t
    print(f"  {len(trains)} trains, {len(alts)} alternates | cumulative unique: {len(all_trains)}")

# Save raw between-station data
out_raw = os.path.join(RAW, "railyatri_between_stations.json")
with open(out_raw, "w", encoding="utf-8") as f:
    json.dump(pair_data, f, indent=2)
print(f"\nSaved between-station data -> {out_raw}")

# ─── PHASE 2: Fetch schedule (stop list) for each unique train ───
print(f"\n=== PHASE 2: Fetch schedule for {len(all_trains)} unique trains ===")
schedule_data = {}
failed = []

for i, (tn, t) in enumerate(list(all_trains.items())):
    tname = t.get("train_name","")
    sched = fetch_schedule(tn)
    if sched:
        schedule_data[tn] = sched
        # Count corridor stops found
        stops = sched.get("station_list", sched.get("stops", sched.get("schedule",[])))
        corridor_stops = [s for s in stops if str(s.get("station_code","")).upper() in CORRIDOR]
        print(f"  [{i+1}/{len(all_trains)}] {tn} {tname[:30]:30s} -> {len(stops)} stops, {len(corridor_stops)} on corridor")
    else:
        failed.append(tn)
        print(f"  [{i+1}/{len(all_trains)}] {tn} {tname[:30]:30s} -> FAILED")
    if (i+1) % 10 == 0:
        time.sleep(1)  # batch pause

out_sched = os.path.join(RAW, "railyatri_schedules.json")
with open(out_sched, "w", encoding="utf-8") as f:
    json.dump(schedule_data, f, indent=2)
print(f"\nSaved schedules for {len(schedule_data)} trains, {len(failed)} failed -> {out_sched}")
if failed:
    print(f"Failed trains: {failed[:20]}")

# ─── PHASE 3: Build the corridor stop table ───
print("\n=== PHASE 3: Build corridor stop table ===")
rows = []
for tn, sched in schedule_data.items():
    t_meta = all_trains.get(tn, {})
    tname  = t_meta.get("train_name", sched.get("train_name",""))
    tt, w  = detect_priority(tname)
    run_days = t_meta.get("run_days", [])

    stops = sched.get("station_list", sched.get("stops", sched.get("schedule",[])))
    if not stops and isinstance(sched, dict):
        # Walk nested structures
        for k, v in sched.items():
            if isinstance(v, list) and len(v) > 2:
                if isinstance(v[0], dict) and any(
                    k2 in v[0] for k2 in ["station_code","stationCode","stn_code"]
                ):
                    stops = v
                    break

    for stop in stops:
        sc = str(stop.get("station_code", stop.get("stationCode", stop.get("stn_code","")))).upper()
        if sc not in CORRIDOR:
            continue
        rows.append({
            "train_number":            tn,
            "train_name":              tname,
            "train_type":              tt,
            "priority_weight":         w,
            "run_days":                ",".join(run_days) if run_days else "Daily",
            "station_code":            sc,
            "station_name":            NAMES.get(sc, sc),
            "distance_from_ndls_km":   DIST.get(sc, 0),
            "scheduled_arrival_min":   to_min(stop.get("arrival",  stop.get("arr",  stop.get("sta")))),
            "scheduled_departure_min": to_min(stop.get("departure",stop.get("dep",  stop.get("std")))),
            "data_source":             "RailYatri-2026 (Live API)",
        })

df = pd.DataFrame(rows)
if not df.empty:
    out_csv = os.path.join(PROC, "train_paths_railyatri.csv")
    df.to_csv(out_csv, index=False)
    n = df["train_number"].nunique()
    print(f"Saved {n} trains with corridor stops, {len(df)} total rows -> {out_csv}")
    print("\nSample:")
    print(df[["train_number","train_name","station_code","scheduled_arrival_min","scheduled_departure_min"]].head(20).to_string())
else:
    print("No corridor stop rows found — schedule API may use different field names.")
    print("Saving raw for inspection.")
    # Show sample of what schedule data looks like
    if schedule_data:
        tn_sample = list(schedule_data.keys())[0]
        print(f"\nSample schedule for {tn_sample}:")
        print(json.dumps(schedule_data[tn_sample], default=str, indent=2)[:1500])
