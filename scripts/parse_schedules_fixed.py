"""
parse_schedules_fixed.py
Parses DataMeet flat schedules.json (417k rows) into
corridor train_paths.csv for NDLS-GZB-ALJN-TDL-ETW-CNB.
Key insight: sort stops by `id` column (sequential stop number),
then check if corridor station indices are non-decreasing.
"""
import json, pandas as pd, sys, os
sys.stdout.reconfigure(encoding="utf-8")

BASE  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW   = os.path.join(BASE, "data", "raw")
PROC  = os.path.join(BASE, "data", "processed")
os.makedirs(PROC, exist_ok=True)

CORRIDOR = ["NDLS","GZB","ALJN","TDL","ETW","CNB"]
DIST     = {"NDLS":0.0,"GZB":25.6,"ALJN":155.6,"TDL":210.6,"ETW":300.6,"CNB":440.0}
NAMES    = {"NDLS":"New Delhi","GZB":"Ghaziabad","ALJN":"Aligarh Junction","TDL":"Tundla Junction","ETW":"Etawah","CNB":"Kanpur Central"}
PRI      = {"VANDE BHARAT":12,"VANDEBHARAT":12,"RAJDHANI":10,"TEJAS":10,"SHATABDI":8,"DURONTO":8,"SUPERFAST":5,"PASSENGER":3,"MEMU":3,"DEMU":3,"FREIGHT":1,"GOODS":1}

def detect_priority(name):
    nu = (name or "").upper()
    for kw, w in PRI.items():
        if kw in nu:
            return kw.title(), w
    if any(k in nu for k in ["EXP","EXPRESS","MAIL"]):
        return "Superfast", 5
    return "Passenger", 3

def to_min(t):
    if t is None or str(t).strip() in ("None","nan",""):
        return None
    s = str(t).strip()
    if ":" in s:
        try:
            p = s.split(":")
            h, m = int(p[0]), int(p[1])
            return h * 60 + m
        except:
            return None
    try:
        return int(float(s))
    except:
        return None

print("Loading schedules.json (80 MB) ...")
with open(os.path.join(RAW,"schedules.json"), encoding="utf-8") as f:
    raw = json.load(f)

print(f"Total rows: {len(raw):,}")
df = pd.DataFrame(raw)
df["station_code"] = df["station_code"].str.strip().str.upper()

# Filter to only corridor-station rows, sort by id (schedule order)
corr_df = df[df["station_code"].isin(CORRIDOR)].sort_values("id").copy()
print(f"Corridor-station rows: {len(corr_df):,}")

# Keep trains that hit 3+ distinct corridor stations
counts = corr_df.groupby("train_number")["station_code"].apply(lambda x: set(x))
good_trains = counts[counts.apply(len) >= 3].index
print(f"Trains with 3+ corridor stops: {len(good_trains)}")

rows = []
skipped_direction = 0
for tn, grp in corr_df[corr_df["train_number"].isin(good_trains)].groupby("train_number"):
    grp = grp.sort_values("id")
    sc_list  = list(grp["station_code"])
    idx_list = [CORRIDOR.index(sc) for sc in sc_list]

    # Accept BOTH directions: pure non-decreasing (NDLS→CNB) or pure non-increasing (CNB→NDLS)
    is_fwd = all(idx_list[i] <= idx_list[i+1] for i in range(len(idx_list)-1))
    is_rev = all(idx_list[i] >= idx_list[i+1] for i in range(len(idx_list)-1))

    if not (is_fwd or is_rev):
        skipped_direction += 1
        continue  # Skip trains that loop/oscillate through corridor

    direction = "NDLS_to_CNB" if is_fwd else "CNB_to_NDLS"
    t_name = grp["train_name"].iloc[0]
    t_type, weight = detect_priority(t_name)

    for _, row in grp.iterrows():
        rows.append({
            "train_number":            tn,
            "train_name":              t_name,
            "train_type":              t_type,
            "priority_weight":         weight,
            "direction":               direction,
            "station_code":            row["station_code"],
            "station_name":            NAMES.get(row["station_code"], row["station_code"]),
            "distance_from_ndls_km":   DIST[row["station_code"]],
            "scheduled_arrival_min":   to_min(row["arrival"]),
            "scheduled_departure_min": to_min(row["departure"]),
            "day":                     int(row.get("day", 1)),
            "stop_id":                 int(row["id"]),
            "data_source":             "DataMeet-GitHub",
        })

print(f"Skipped (oscillating direction): {skipped_direction}")
out_df = pd.DataFrame(rows)
out_path = os.path.join(PROC, "train_paths.csv")
out_df.to_csv(out_path, index=False)
n_trains = out_df["train_number"].nunique() if not out_df.empty else 0
print(f"\nSAVED: {n_trains} trains, {len(out_df)} stop-rows -> {out_path}")

if not out_df.empty:
    print("\nDirection split:")
    print(out_df.drop_duplicates("train_number").groupby("direction").size().to_string())
    print("\nTrain type breakdown:")
    print(out_df.drop_duplicates("train_number").groupby("train_type").size().sort_values(ascending=False).to_string())
    print("\nTop 20 trains (by priority):")
    top = out_df.drop_duplicates("train_number").sort_values("priority_weight",ascending=False)[["train_number","train_name","train_type","priority_weight","direction"]].head(20)
    print(top.to_string(index=False))
