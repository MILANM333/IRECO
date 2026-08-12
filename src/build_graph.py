import networkx as nx
import pandas as pd
import json
from typing import Dict, Any, List

def build_railway_network(stations_df: pd.DataFrame, schedules_df: pd.DataFrame) -> nx.DiGraph:
    """Builds a NetworkX directed graph from stations and schedules."""
    G = nx.DiGraph()
    
    # Add nodes
    for _, row in stations_df.iterrows():
        node_id = row.get("node_id", row.get("station_code"))
        G.add_node(
            node_id,
            loop_capacity=row.get("loop_lines", 2),
            loop_length_m=row.get("max_loop_length_meters", 700.0),
            zone=row.get("zone", "NR"),
            lat=row.get("lat", 0.0),
            lon=row.get("lon", 0.0)
        )
        
    # Add edges from consecutive stops
    for train_id, group in schedules_df.groupby("train_number"):
        group = group.sort_values("arrival") # Assuming arrival time indicates sequence
        stations = group["station_code"].tolist()
        for i in range(len(stations) - 1):
            u, v = stations[i], stations[i+1]
            if not G.has_edge(u, v):
                G.add_edge(u, v, distance_km=10.0, max_speed_kmh=100.0, num_tracks=2, kavach_enabled=False, signaling="Absolute_Block")
                
    return G

def enrich_graph_with_osm(G: nx.DiGraph, osm_data: Dict[str, Any]) -> nx.DiGraph:
    """Updates node coordinates from OSM data."""
    # Simplified mock implementation
    for node, data in G.nodes(data=True):
        if 'lat' in data and data['lat'] == 0.0:
            data['lat'] = 28.0 # Dummy
            data['lon'] = 77.0 # Dummy
    return G

def add_edge_attributes(G: nx.DiGraph, edge_data: List[Dict[str, Any]]) -> nx.DiGraph:
    """Adds attributes to edges from a list of dicts."""
    for data in edge_data:
        u = data.get("source_node")
        v = data.get("target_node")
        if G.has_edge(u, v):
            G[u][v].update(data)
    return G

def get_corridor_subgraph(G: nx.DiGraph, start_station: str, end_station: str) -> nx.DiGraph:
    """Extracts a subgraph for a specific corridor using shortest path."""
    try:
        path = nx.shortest_path(G, source=start_station, target=end_station)
        return G.subgraph(path).copy()
    except nx.NetworkXNoPath:
        print(f"No path between {start_station} and {end_station}")
        return nx.DiGraph()

def export_graph_geojson(G: nx.DiGraph, output_path: str):
    """Exports graph as GeoJSON for Folium visualization."""
    features = []
    for node, data in G.nodes(data=True):
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [data.get("lon", 0), data.get("lat", 0)]},
            "properties": {"id": node, **data}
        })
    geojson = {"type": "FeatureCollection", "features": features}
    with open(output_path, 'w') as f:
        json.dump(geojson, f)

def print_graph_stats(G: nx.DiGraph):
    """Prints node count, edge count, isolated nodes, density."""
    print(f"Nodes: {G.number_of_nodes()}")
    print(f"Edges: {G.number_of_edges()}")
    print(f"Isolated nodes: {list(nx.isolates(G))}")
    if G.number_of_nodes() > 1:
        print(f"Density: {nx.density(G):.4f}")
