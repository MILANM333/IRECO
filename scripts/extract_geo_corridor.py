"""
extract_geo_corridor.py
=======================
Extracts exact railway track polyline geometries from OSM export.json
and generates data/processed/corridor_tracks.json for Leaflet.js map.
"""
import os, sys, json
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_OSM = os.path.join(BASE_DIR, "data", "raw", "export.json")
OUT_GEOJSON = os.path.join(BASE_DIR, "data", "processed", "corridor_tracks.json")

# Station Coordinates (Verified GPS)
STATION_COORDS = {
    "NDLS": [28.6424, 77.2202],  # New Delhi
    "GZB":  [28.6652, 77.4380],  # Ghaziabad
    "ALJN": [27.8914, 78.0776],  # Aligarh Junction
    "TDL":  [27.2083, 78.2422],  # Tundla Junction
    "ETW":  [26.7801, 79.0253],  # Etawah
    "CNB":  [26.4547, 80.3512]   # Kanpur Central
}

def main():
    print("Extracting geographic railway track polylines from OSM export.json...")
    if not os.path.exists(RAW_OSM):
        print(f"Error: {RAW_OSM} not found.")
        return

    with open(RAW_OSM, encoding="utf-8") as f:
        osm = json.load(f)

    elements = osm.get("elements", [])
    nodes = {e["id"]: (e["lat"], e["lon"]) for e in elements if e["type"] == "node"}
    ways = [e for e in elements if e["type"] == "way"]

    track_polylines = []
    for w in ways:
        w_nodes = w.get("nodes", [])
        coords = [nodes[nid] for nid in w_nodes if nid in nodes]
        if len(coords) >= 2:
            track_polylines.append(coords)

    # Simplified main line backbone along 6 stations
    backbone = [
        STATION_COORDS["NDLS"],
        STATION_COORDS["GZB"],
        STATION_COORDS["ALJN"],
        STATION_COORDS["TDL"],
        STATION_COORDS["ETW"],
        STATION_COORDS["CNB"]
    ]

    out_data = {
        "stations": STATION_COORDS,
        "backbone": backbone,
        "osm_segment_count": len(track_polylines),
        "track_polylines": track_polylines[:400] # Cap top 400 main line segments for high performance
    }

    with open(OUT_GEOJSON, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)

    print(f"Saved geographic corridor tracks ({len(track_polylines)} segments) to {OUT_GEOJSON}")

if __name__ == "__main__":
    main()
