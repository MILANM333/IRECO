import pandas as pd
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Set, Dict

PRIORITY_WEIGHTS: Dict[str, float] = {
    'ART': 100.0,
    'ARME': 100.0,
    'VVIP': 100.0,
    'Presidential': 100.0,
    'VandeBharat': 12.0,
    'Vande Bharat': 12.0,
    'Rajdhani': 10.0,
    'Tejas': 10.0,
    'Shatabdi': 8.0,
    'Duronto': 8.0,
    'Superfast': 5.0,
    'Passenger': 3.0,
    'MEMU': 3.0,
    'DEMU': 3.0,
    'Freight': 1.0,
    'Container': 1.0,
    'Goods': 1.0
}

HARD_CONSTRAINT_TYPES: Set[str] = {'ART', 'ARME', 'VVIP', 'Presidential'}

@dataclass
class TrainStop:
    station_code: str
    sched_arr_min: Optional[float]
    sched_dep_min: Optional[float]
    actual_arr_min: Optional[float] = None
    actual_dep_min: Optional[float] = None
    platform: Optional[int] = None
    loop_assigned: bool = False

@dataclass
class TrainPath:
    train_number: str
    train_name: str
    train_type: str
    priority_weight: float
    is_hard_constraint: bool
    max_speed_kmh: float
    length_m: float
    loco_class: str
    stops: List[TrainStop]

    @property
    def origin(self) -> str:
        return self.stops[0].station_code if self.stops else ""

    @property
    def destination(self) -> str:
        return self.stops[-1].station_code if self.stops else ""

    @property
    def sched_origin_dep(self) -> Optional[float]:
        return self.stops[0].sched_dep_min if self.stops else None

    @property
    def total_sched_runtime_min(self) -> float:
        if not self.stops:
            return 0.0
        start = self.stops[0].sched_dep_min
        end = self.stops[-1].sched_arr_min
        if start is not None and end is not None:
            return end - start
        return 0.0

    def get_stop(self, station_code: str) -> Optional[TrainStop]:
        for stop in self.stops:
            if stop.station_code == station_code:
                return stop
        return None

class SpaceTimeNetwork:
    """
    Space-Time Network for train optimization.
    """
    def __init__(self, stations: List[str], base_time_min: float = 360.0, horizon_min: int = 240, slot_min: int = 5):
        self.stations = stations
        self.base_time_min = base_time_min
        self.horizon_min = horizon_min
        self.slot_min = slot_min
        self.num_slots = self.horizon_min // self.slot_min
        self.nodes = self._build_nodes()
        self.train_paths: List[TrainPath] = []
        self._trajectories: Dict[str, List[dict]] = {}
        
        # Assume these are the standard distances from NDLS
        self.distances = {
            "NDLS": 0.0,
            "GZB": 25.6,
            "ALJN": 155.6,
            "TDL": 210.6,
            "ETW": 300.6,
            "CNB": 440.0,
        }

    def _build_nodes(self) -> Dict[Tuple[str, int], Dict]:
        nodes = {}
        for station in self.stations:
            for slot in range(self.num_slots):
                abs_time = self.base_time_min + slot * self.slot_min
                nodes[(station, slot)] = {
                    'station': station,
                    'absolute_time_min': abs_time
                }
        return nodes

    def add_train_path(self, train: TrainPath):
        """Adds train's movement as directed edges in the space-time graph."""
        if not train.stops or train.sched_origin_dep is None or train.stops[-1].sched_arr_min is None:
            return
            
        start_min = train.sched_origin_dep
        end_min = train.stops[-1].sched_arr_min
        
        if start_min >= self.base_time_min + self.horizon_min or end_min < self.base_time_min:
            raise ValueError(f"Train {train.train_number} scheduled times fall outside horizon.")
            
        self.train_paths.append(train)
        
        trajectory = []
        for stop in train.stops:
            arr_min = stop.sched_arr_min
            dep_min = stop.sched_dep_min
            
            arr_slot = None
            if arr_min is not None:
                arr_slot = int((arr_min - self.base_time_min) // self.slot_min)
            
            dep_slot = None
            if dep_min is not None:
                dep_slot = int((dep_min - self.base_time_min) // self.slot_min)
                
            trajectory.append({
                'station': stop.station_code,
                'sched_arr': arr_min,
                'sched_dep': dep_min,
                'arr_slot': arr_slot,
                'dep_slot': dep_slot
            })
            
        self._trajectories[train.train_number] = trajectory

    def get_conflicts(self) -> List[Tuple[str, str, str, int]]:
        """Returns list of (train_i_id, train_j_id, station, slot) where two trains occupy the same station at the same time slot."""
        occupancies = {}
        for train_id, traj in self._trajectories.items():
            for point in traj:
                arr_slot = point['arr_slot']
                dep_slot = point['dep_slot']
                if arr_slot is not None and dep_slot is not None:
                    start = max(0, arr_slot)
                    end = min(self.num_slots - 1, dep_slot)
                    for slot in range(start, end + 1):
                        key = (point['station'], slot)
                        if key not in occupancies:
                            occupancies[key] = []
                        if train_id not in occupancies[key]:
                            occupancies[key].append(train_id)
                elif arr_slot is not None:
                    if 0 <= arr_slot < self.num_slots:
                        key = (point['station'], arr_slot)
                        if key not in occupancies:
                            occupancies[key] = []
                        if train_id not in occupancies[key]:
                            occupancies[key].append(train_id)
                elif dep_slot is not None:
                    if 0 <= dep_slot < self.num_slots:
                        key = (point['station'], dep_slot)
                        if key not in occupancies:
                            occupancies[key] = []
                        if train_id not in occupancies[key]:
                            occupancies[key].append(train_id)
                        
        conflicts = []
        for (station, slot), trains in occupancies.items():
            if len(trains) > 1:
                for i in range(len(trains)):
                    for j in range(i + 1, len(trains)):
                        conflicts.append((trains[i], trains[j], station, slot))
        return conflicts

    def get_block_section_trains(self, from_station: str, to_station: str) -> List[Tuple[str, int]]:
        """Returns (train_id, entry_slot) for all trains on this block section, sorted by entry_slot."""
        section_trains = []
        for train_id, traj in self._trajectories.items():
            for i in range(len(traj) - 1):
                if traj[i]['station'] == from_station and traj[i+1]['station'] == to_station:
                    entry_slot = traj[i]['dep_slot']
                    if entry_slot is not None and 0 <= entry_slot < self.num_slots:
                        section_trains.append((train_id, entry_slot))
        return sorted(section_trains, key=lambda x: x[1])

    def compute_trajectory(self, train: TrainPath) -> pd.DataFrame:
        """Returns DataFrame with columns: station, sched_arr, sched_dep, slot_arr, slot_dep, delay_min"""
        traj = self._trajectories.get(train.train_number, [])
        data = []
        for point in traj:
            data.append({
                'station': point['station'],
                'sched_arr': point['sched_arr'],
                'sched_dep': point['sched_dep'],
                'slot_arr': point['arr_slot'],
                'slot_dep': point['dep_slot'],
                'delay_min': 0.0  # Placeholder
            })
        return pd.DataFrame(data)

    def export_control_chart_data(self) -> pd.DataFrame:
        """Time-distance chart data for all trains."""
        data = []
        for train in self.train_paths:
            for stop in train.stops:
                dist = self.distances.get(stop.station_code, 0.0)
                if stop.sched_arr_min is not None:
                    data.append({
                        'train_number': train.train_number,
                        'station': stop.station_code,
                        'distance_km_from_origin': dist,
                        'time_min': stop.sched_arr_min
                    })
                if stop.sched_dep_min is not None and stop.sched_dep_min != stop.sched_arr_min:
                    data.append({
                        'train_number': train.train_number,
                        'station': stop.station_code,
                        'distance_km_from_origin': dist,
                        'time_min': stop.sched_dep_min
                    })
        return pd.DataFrame(data)

    def __repr__(self) -> str:
        return f"<SpaceTimeNetwork nodes={len(self.nodes)} horizon={self.horizon_min}min trains={len(self.train_paths)}>"
