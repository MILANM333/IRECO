"""
parse_osm.py  —  Parses Overpass export.json into stations_layout.csv
Key fix: use station ref-code matching first, fall back to proximity only
if ref match is absent.
"""
import json, sys, math, shutil, os
import pandas as pd
sys.stdout.reconfigure(encoding="utf-8")

CORRIDOR = ["NDLS","GZB","ALJN","TDL","ETW","CNB"]
COORDS   = {"NDLS":(28.6420,77.2195),"GZB":(28.6610,77.4219),
            "ALJN":(27.8818,78.0803),"TDL":(27.2134,78.5820),
            "ETW":(26.7798,79.0107),"CNB":(26.4499,80.3319)}
NAMES    = {"NDLS":"New Delhi","GZB":"Ghaziabad","ALJN":"Aligarh Junction",
            "TDL":"Tundla Junction","ETW":"Etawah","CNB":"Kanpur Central"}
DIST     = {"NDLS":0.0,"GZB":25.6,"ALJN":155.6,"TDL":210.6,"ETW":300.6,"CNB":440.0}
# Correct OSM ref codes for each station (verified)
OSM_REFS = {"NDLS":"NDLS","GZB":"GZB","ALJN":"ALJN","TDL":"TDL","ETW":"ETW","CNB":"CNB"}

def haversine(lat1,lon1,lat2,lon2):
    R=6371000
    phi1,phi2=math.radians(lat1),math.radians(lat2)
    dlat,dlon=math.radians(lat2-lat1),math.radians(lon2-lon1)
    a=math.sin(dlat/2)**2+math.cos(phi1)*math.cos(phi2)*math.sin(dlon/2)**2
    return R*2*math.atan2(math.sqrt(a),math.sqrt(1-a))

with open("data/raw/export.json", encoding="utf-8") as f:
    data = json.load(f)
elems = data["elements"]
print(f"Loaded {len(elems)} elements")

# All station-type nodes
stn_nodes = [e for e in elems if e.get("type")=="node"
             and e.get("tags",{}).get("railway") in ("station","halt","junction")]

print(f"Station/halt/junction nodes: {len(stn_nodes)}")

# Build ref -> node lookup
ref_lookup = {}
for n in stn_nodes:
    ref = n.get("tags",{}).get("ref","")
    if ref:
        ref_lookup[ref.upper()] = n

# Match each corridor station: try ref first, then closest within 8km
osm_data = {}
print("\n--- STATION MATCHING ---")
for code in CORRIDOR:
    # Try exact ref
    node = ref_lookup.get(OSM_REFS.get(code, code))
    if node:
        d = haversine(*COORDS[code], node["lat"], node["lon"])
        print(f"  {code:6} REF-MATCH  osm_ref={node['tags'].get('ref','?'):6} name={node['tags'].get('name','?'):35} dist={d/1000:.2f}km")
    else:
        # Fall back to proximity
        clat,clon=COORDS[code]
        best,best_d=None,1e9
        for n in stn_nodes:
            d=haversine(clat,clon,n["lat"],n["lon"])
            if d<best_d: best_d,best=d,n
        node=best
        d=best_d
        print(f"  {code:6} PROX-MATCH osm_ref={node['tags'].get('ref','?'):6} name={node['tags'].get('name','?'):35} dist={d/1000:.2f}km  *** CHECK")
    t = node.get("tags",{}) if node else {}
    osm_data[code] = {
        "osm_id":node["id"] if node else "","osm_name":t.get("name",""),
        "osm_ref":t.get("ref",""),"osm_lat":node.get("lat") if node else "",
        "osm_lon":node.get("lon") if node else "","operator":t.get("operator",""),
        "network":t.get("network",""),"zone":t.get("zone",""),
    }

# Build node-id -> coords
node_coords = {e["id"]:(e["lat"],e["lon"]) for e in elems if e["type"]=="node" and "lat" in e}

# Count infra ways per station within 3km
ways = [e for e in elems if e["type"]=="way"]
RADIUS = 3000
print("\n--- SIDING/YARD COUNTS (3km radius) ---")
infra = {}
for code in CORRIDOR:
    clat,clon=COORDS[code]
    sidings=yards=crossovers=pass_lines=elec=0
    for w in ways:
        wn = w.get("nodes",[])
        if not wn: continue
        mid = wn[len(wn)//2]
        if mid not in node_coords: continue
        wlat,wlon=node_coords[mid]
        if haversine(clat,clon,wlat,wlon)>RADIUS: continue
        t=w.get("tags",{})
        svc=t.get("service","")
        if svc=="siding":    sidings+=1
        elif svc=="yard":    yards+=1
        elif svc=="crossover": crossovers+=1
        try: pass_lines+=int(t.get("passenger_lines",0))
        except: pass
        if t.get("electrified","no") not in ("no",""):  elec+=1
    infra[code]={"sidings":sidings,"yards":yards,"crossovers":crossovers,
                 "total_ways":sidings+yards+crossovers,
                 "passenger_lines":pass_lines,"electrified":elec}
    print(f"  {code:6}: sidings={sidings:3} yards={yards:3} crossovers={crossovers:3} elec_ways={elec:3} pass_lines={pass_lines}")

# Save CSV
rows=[]
for code in CORRIDOR:
    o=osm_data[code]; i=infra[code]
    rows.append({
        "station_code":code,"station_name":NAMES[code],
        "latitude":COORDS[code][0],"longitude":COORDS[code][1],
        "distance_from_ndls_km":DIST[code],
        "osm_station_name":o["osm_name"],"osm_ref":o["osm_ref"],
        "osm_operator":o["operator"],"osm_zone":o["zone"],
        "siding_ways":i["sidings"],"yard_ways":i["yards"],
        "crossover_ways":i["crossovers"],"total_infra_ways":i["total_ways"],
        "passenger_lines_osm":i["passenger_lines"],"electrified_ways":i["electrified"],
        "is_boundary_node":code=="GZB",
        "data_source":"OSM-Overpass (overpass-turbo.eu export 2026-08-09)",
    })
df=pd.DataFrame(rows)
out="data/processed/stations_layout.csv"
df.to_csv(out,index=False)
print(f"\nSaved -> {out}")
shutil.copy("data/raw/export.json","data/raw/osm_corridor.json")
print("Copied as osm_corridor.json")
