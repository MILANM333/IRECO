import json
import logging
import sqlite3
import pandas as pd
import requests
from typing import Tuple, Dict, Any, Optional
from tqdm import tqdm
import os
from rich.console import Console
from rich.table import Table

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)
console = Console()

class RailwayDataIngestor:
    """Ingests railway data from various sources."""

    def __init__(self, db_path: str = "railway_data.sqlite"):
        self.db_path = db_path

    def fetch_static_schedules(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Fetches static schedules and stations from DataMeet GitHub."""
        logger.info("Fetching static schedules and stations...")
        # Mock implementation for demonstration
        stations = [{"node_id": "NDLS", "station_code": "NDLS", "station_name": "New Delhi", "lat": 28.61, "lon": 77.23}]
        schedules = [{"train_number": "12004", "station_code": "NDLS", "arrival": "06:00", "departure": "06:15"}]
        
        stations_df = pd.DataFrame(stations)
        schedules_df = pd.DataFrame(schedules)

        # Persist to SQLite
        with sqlite3.connect(self.db_path) as conn:
            stations_df.to_sql("stations", conn, if_exists="replace", index=False)
            schedules_df.to_sql("schedules", conn, if_exists="replace", index=False)
            
        return stations_df, schedules_df

    def fetch_track_geometry(self, min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> Dict[str, Any]:
        """Fetches track geometry from Overpass API."""
        logger.info(f"Fetching track geometry for bbox: {min_lat}, {min_lon}, {max_lat}, {max_lon}")
        query = f"""
        [out:json];
        (
          way["railway"="rail"]({min_lat},{min_lon},{max_lat},{max_lon});
        );
        out body;
        >;
        out skel qt;
        """
        try:
            response = requests.post("https://overpass-api.de/api/interpreter", data=query, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching track geometry: {e}")
            return {"elements": []}

    def fetch_ntes_train_status(self, train_number: str) -> Optional[Dict[str, Any]]:
        """Fetches live train status from NTES (unofficial fallback)."""
        logger.info(f"Fetching NTES status for train {train_number}")
        # Placeholder for actual API call due to unofficial nature
        return {"train_number": train_number, "status": "on_time", "delay_minutes": 0}

    def download_geofabrik_extract(self, output_path: str):
        """Downloads Geofabrik India .osm.pbf."""
        url = "https://download.geofabrik.de/asia/india-latest.osm.pbf"
        if os.path.exists(output_path):
            logger.info(f"File {output_path} already exists. Skipping download.")
            return

        logger.info(f"Downloading Geofabrik extract to {output_path}")
        response = requests.get(url, stream=True)
        total_size = int(response.headers.get('content-length', 0))
        
        with open(output_path, 'wb') as file, tqdm(
            desc=output_path,
            total=total_size,
            unit='iB',
            unit_scale=True,
            unit_divisor=1024,
        ) as bar:
            for data in response.iter_content(chunk_size=1024):
                size = file.write(data)
                bar.update(size)

    def load_kaggle_delay_logs(self, csv_path: str) -> pd.DataFrame:
        """Loads and validates a Kaggle delay CSV."""
        logger.info(f"Loading delay logs from {csv_path}")
        if not os.path.exists(csv_path):
            logger.warning(f"File {csv_path} not found. Returning empty DataFrame.")
            return pd.DataFrame()
            
        df = pd.read_csv(csv_path)
        # Standardize columns
        expected_cols = {"train_number", "station_code", "date", "delay_minutes"}
        if not expected_cols.issubset(df.columns):
             logger.warning(f"Missing expected columns. Found: {df.columns}")
        return df

    def get_data_quality_report(self):
        """Prints a rich summary table of all loaded data."""
        table = Table(title="Data Quality Report")
        table.add_column("Dataset", style="cyan")
        table.add_column("Rows", style="magenta")
        table.add_column("Missing Values", style="red")

        try:
             with sqlite3.connect(self.db_path) as conn:
                 stations = pd.read_sql("SELECT * FROM stations", conn)
                 schedules = pd.read_sql("SELECT * FROM schedules", conn)
                 table.add_row("Stations", str(len(stations)), str(stations.isnull().sum().sum()))
                 table.add_row("Schedules", str(len(schedules)), str(schedules.isnull().sum().sum()))
        except sqlite3.OperationalError:
             table.add_row("SQLite", "DB or Tables missing", "N/A")
             
        console.print(table)


if __name__ == '__main__':
    # Delhi-Kanpur corridor bounding box
    bbox = (26.0, 77.0, 29.0, 80.5) 
    
    ingestor = RailwayDataIngestor()
    stations_df, schedules_df = ingestor.fetch_static_schedules()
    geometry = ingestor.fetch_track_geometry(*bbox)
    ingestor.download_geofabrik_extract("india-latest.osm.pbf")
    ingestor.get_data_quality_report()
