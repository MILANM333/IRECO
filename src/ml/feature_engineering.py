import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any
from datetime import datetime

__all__ = [
    'FEATURES',
    'encode_hour_cyclical',
    'is_fog_season',
    'compute_section_load_ratio',
    'compute_time_to_next_loop',
    'build_feature_row',
    'build_feature_matrix'
]

FEATURES = [
    'current_delay_min',        # Observed delay at last station (minutes)
    'section_load_ratio',       # (active trains in section) / (theoretical capacity) 
    'freight_density',          # Freight trains per hour on this section
    'time_to_next_loop_min',    # Distance_to_next_loop_km / current_speed_kmh * 60
    'hour_sin',                 # sin(2π × hour / 24) — cyclical encoding
    'hour_cos',                 # cos(2π × hour / 24) — cyclical encoding  
    'is_fog_season',            # 1 if Nov 15 – Feb 15, else 0
    'preceding_train_delay_min',# Delay of the train immediately ahead on same block
    'buffer_time_min',          # Scheduled headway - minimum headway (schedule slack)
]

def encode_hour_cyclical(hour: float) -> Tuple[float, float]:
    """Cyclical encoding for hour of the day (0-23.99)."""
    hour_sin = np.sin(2 * np.pi * hour / 24.0)
    hour_cos = np.cos(2 * np.pi * hour / 24.0)
    return float(hour_sin), float(hour_cos)

def is_fog_season(date: datetime) -> int:
    """Returns 1 if date is between Nov 15 and Feb 15, else 0."""
    month = date.month
    day = date.day
    if (month == 11 and day >= 15) or month == 12 or month == 1 or (month == 2 and day <= 15):
        return 1
    return 0

def compute_section_load_ratio(trains_in_section: int, section_length_km: float, avg_speed_kmh: float = 80.0, min_headway_min: float = 3.0) -> float:
    """
    Computes load ratio relative to theoretical capacity.
    theoretical_capacity = (section_length_km / avg_speed_kmh) * (60.0 / min_headway_min)
    """
    if avg_speed_kmh <= 0 or min_headway_min <= 0:
        return 0.0
    theoretical_capacity = (section_length_km / avg_speed_kmh) * (60.0 / min_headway_min)
    if theoretical_capacity == 0:
        return 0.0
    return float(trains_in_section / theoretical_capacity)

def compute_time_to_next_loop(distance_to_next_loop_km: float, current_speed_kmh: float) -> float:
    """Time in minutes to reach the next loop."""
    if current_speed_kmh <= 0:
        return float('inf')
    return float((distance_to_next_loop_km / current_speed_kmh) * 60.0)

def build_feature_row(state: Dict[str, Any]) -> Dict[str, float]:
    """Builds a 9-feature row from raw state dict ready for the model."""
    hour = state.get('hour', 0.0)
    hour_sin, hour_cos = encode_hour_cyclical(hour)
    
    date = state.get('date', datetime.now())
    fog = float(is_fog_season(date))
    
    trains_in_section = state.get('trains_in_section', 0)
    section_length_km = state.get('section_length_km', 10.0)
    avg_speed = state.get('avg_speed_kmh', 80.0)
    min_headway = state.get('min_headway_min', 3.0)
    load_ratio = compute_section_load_ratio(trains_in_section, section_length_km, avg_speed, min_headway)
    
    dist_loop = state.get('distance_to_next_loop_km', 0.0)
    curr_speed = state.get('current_speed_kmh', 80.0)
    time_to_loop = compute_time_to_next_loop(dist_loop, curr_speed)
    
    row = {
        'current_delay_min': float(state.get('observed_delay', 0.0)),
        'section_load_ratio': load_ratio,
        'freight_density': float(state.get('freight_density', 0.0)),
        'time_to_next_loop_min': time_to_loop,
        'hour_sin': hour_sin,
        'hour_cos': hour_cos,
        'is_fog_season': fog,
        'preceding_train_delay_min': float(state.get('preceding_train_delay', 0.0)),
        'buffer_time_min': float(state.get('buffer_time_min', 0.0))
    }
    return row

def build_feature_matrix(delay_logs_df: pd.DataFrame) -> pd.DataFrame:
    """Builds full feature matrix from a delay log DataFrame."""
    rows = []
    for _, row_data in delay_logs_df.iterrows():
        state = row_data.to_dict()
        if 'date' in state and isinstance(state['date'], str):
            try:
                state['date'] = pd.to_datetime(state['date'])
            except:
                state['date'] = datetime.now()
        
        feature_row = build_feature_row(state)
        rows.append(feature_row)
        
    # Maintain column order as specified in FEATURES list
    return pd.DataFrame(rows, columns=FEATURES)
