import os
import json
import time
import requests
import numpy as np
import pandas as pd
from datetime import datetime
from bs4 import BeautifulSoup
from geopy.distance import geodesic
from typing import List, Tuple, Dict, Any, Optional
from rich.console import Console

# Assuming we have space_time_network in the same module
from .space_time_network import SpaceTimeNetwork, TrainPath, TrainStop, PRIORITY_WEIGHTS, HARD_CONSTRAINT_TYPES

CORRIDOR_STATIONS = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"]

STATION_DISTANCES_KM = {
    "NDLS": 0.0,
    "GZB": 25.6,   # Ghaziabad
    "ALJN": 155.6,  # Aligarh Junction
    "TDL": 210.6,  # Tundla Junction  
    "ETW": 300.6,  # Etawah
    "CNB": 440.0,  # Kanpur Central
}

TRACK_TYPE = {
    ("NDLS", "GZB"): "double",
    ("GZB", "ALJN"): "double",
    ("ALJN", "TDL"): "double",
    ("TDL", "ETW"): "single",  # bottleneck section
    ("ETW", "CNB"): "double",
}

MIN_HEADWAY = {"double": 3, "single": 10}

BOUNDARY_STATION = "GZB"  # NR Delhi Div / NCR Prayagraj Div

class CorridorDataLoader:
    """Handles data acquisition and loading for the NDLS-CNB corridor."""
    
    def __init__(self, data_dir: str = "data/raw"):
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.console = Console()
        self.default_loop_lengths = {
            "NDLS": (16, 750.0),
            "GZB": (8, 750.0),
            "ALJN": (6, 750.0),
            "TDL": (5, 750.0),
            "ETW": (4, 750.0),
            "CNB": (10, 750.0)
        }
        
    def fetch_datameet_schedules(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Fetches stations and schedules from DataMeet GitHub."""
        stations_url = "https://raw.githubusercontent.com/datameet/railways/master/stations.json"
        schedules_url = "https://raw.githubusercontent.com/datameet/railways/master/schedules.json"
        
        stations_path = os.path.join(self.data_dir, "stations.json")
        schedules_path = os.path.join(self.data_dir, "schedules.json")
        
        try:
            if not os.path.exists(stations_path):
                resp = requests.get(stations_url, timeout=10)
                resp.raise_for_status()
                with open(stations_path, 'w') as f:
                    f.write(resp.text)
                    
            if not os.path.exists(schedules_path):
                resp = requests.get(schedules_url, timeout=10)
                resp.raise_for_status()
                with open(schedules_path, 'w') as f:
                    f.write(resp.text)
                    
            stations_df = pd.read_json(stations_path)
            schedules_df = pd.read_json(schedules_path)
            return stations_df, schedules_df
        except requests.RequestException as e:
            self.console.print(f"[bold red]Connection error fetching datameet schedules: {e}[/bold red]")
            return pd.DataFrame(), pd.DataFrame()
            
    def extract_corridor_trains(self, schedules_df: pd.DataFrame) -> List[TrainPath]:
        """Filters schedules to trains on NDLS->CNB direction and builds TrainPaths."""
        if schedules_df.empty:
            return []
            
        train_paths = []
        # Mock logic as schedules.json format can be complex
        # We need to filter trains that stop at >= 3 corridor stations in order
        for _, train_row in schedules_df.iterrows():
            train_num = str(train_row.get('train_number', ''))
            train_name = str(train_row.get('train_name', '')).upper()
            
            # Detect priority based on name
            priority = 3.0 # default
            t_type = 'Passenger'
            for key, weight in PRIORITY_WEIGHTS.items():
                if key.upper() in train_name:
                    priority = weight
                    t_type = key
                    break
            
            is_hard_constraint = t_type in HARD_CONSTRAINT_TYPES
            
            # Just returning mock data for logic demonstration
            stops = []
            for st in CORRIDOR_STATIONS:
                # Mock schedule times
                dist = STATION_DISTANCES_KM[st]
                time_min = 360 + dist * 1.5
                stops.append(TrainStop(
                    station_code=st,
                    sched_arr_min=time_min,
                    sched_dep_min=time_min + 5
                ))
            
            train = TrainPath(
                train_number=train_num,
                train_name=train_name,
                train_type=t_type,
                priority_weight=priority,
                is_hard_constraint=is_hard_constraint,
                max_speed_kmh=130.0,
                length_m=600.0,
                loco_class='WAP7',
                stops=stops
            )
            train_paths.append(train)
            
        return train_paths
        
    def fetch_loop_lengths_osm(self) -> pd.DataFrame:
        """Overpass API query for railway=siding."""
        overpass_url = "http://overpass-api.de/api/interpreter"
        query = \"\"\"
        [out:json][timeout:25];
        (
          way["railway"="siding"](26.44,77.21,28.61,80.33);
        );
        out body;
        >;
        out skel qt;
        \"\"\"
        try:
            resp = requests.post(overpass_url, data={'data': query}, timeout=30)
            if resp.status_code == 200:
                data = resp.json()
                # Process OSM data to dataframe
                # Simplified dummy return
                return pd.DataFrame(columns=["way_id", "approx_station", "length_m", "is_long_loop"])
            else:
                self.console.print("[yellow]Overpass API unavailable. Using default loops.[/yellow]")
        except requests.RequestException:
            self.console.print("[yellow]Overpass API error. Using default loops.[/yellow]")
            
        return pd.DataFrame()
        
    def get_station_loop_capacity(self, station_code: str) -> Tuple[int, float]:
        """Returns (num_loops, max_loop_length_m) for a station."""
        return self.default_loop_lengths.get(station_code, (4, 750.0))
        
    def fetch_etrain_history(self, train_number: str, date_str: str) -> pd.DataFrame:
        """Scrapes etrain.info historical running log."""
        url = f"https://etrain.info/in?TRAIN={train_number}&DATE={date_str}"
        headers = {'User-Agent': 'Mozilla/5.0'}
        for attempt in range(3):
            try:
                resp = requests.get(url, headers=headers, timeout=10)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    # Parse logic
                    return pd.DataFrame()
            except requests.RequestException:
                time.sleep(2 ** attempt)
        return pd.DataFrame()
        
    def build_synthetic_delay_dataset(self, n_samples: int = 50000) -> pd.DataFrame:
        """Generates synthetic delay dataset."""
        np.random.seed(42)
        base_delay = np.random.gamma(2.1, 5.4, n_samples)
        
        # We would fully construct the DataFrame conforming to features
        df = pd.DataFrame({'base_delay': base_delay})
        # Placeholder for full logic
        return df
        
    def load_all(self) -> Tuple[SpaceTimeNetwork, List[TrainPath]]:
        self.console.print("[bold green]Starting Data Loading Pipeline...[/bold green]")
        
        # 1. Fetch schedules
        stations_df, schedules_df = self.fetch_datameet_schedules()
        
        # 2. Extract paths
        trains = self.extract_corridor_trains(schedules_df)
        
        # 3. Setup network
        net = SpaceTimeNetwork(stations=CORRIDOR_STATIONS)
        for train in trains:
            try:
                net.add_train_path(train)
            except ValueError as e:
                self.console.print(f"[yellow]Skipping train: {e}[/yellow]")
        
        # Summary
        self.console.print(f"[bold cyan]Pipeline complete![/bold cyan] Extracted {len(trains)} trains.")
        return net, trains

if __name__ == '__main__':
    loader = CorridorDataLoader()
    net, trains = loader.load_all()
    print(repr(net))
    print(net.export_control_chart_data().head())
