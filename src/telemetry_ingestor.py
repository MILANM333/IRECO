"""
telemetry_ingestor.py
======================
Ingests live real-time train telemetry (ISRO RTIS Satellite NavIC GPS, Axle Counters, 
and NTES Live Lateness deltas) to construct the ground-truth state tensor S_t.
"""

import math
import numpy as np

class TelemetryIngestor:
    def __init__(self, corridor_length_km=440.0):
        self.corridor_length_km = corridor_length_km
        self.telemetry_cache = {}

    def process_rtis_pulse(self, train_id, lat, lon, current_speed_kmh, delay_min, distance_km):
        """
        Ingests a 30-second ISRO RTIS satellite GPS pulse for a locomotive.
        """
        record = {
            "train_id": str(train_id),
            "lat": lat,
            "lon": lon,
            "speed_kmh": current_speed_kmh,
            "speed_ms": current_speed_kmh / 3.6,
            "delay_min": delay_min,
            "distance_km": distance_km,
            "timestamp": "30s_pulse_active"
        }
        self.telemetry_cache[str(train_id)] = record
        return record

    def build_state_tensor(self, train_agents):
        """
        Constructs the multi-modal Unified State Vector S_t combining:
        1. Numerical Lateness (delay_min)
        2. Physical Telemetry (distance_km, speed_ms)
        3. Priority Rank Weights
        """
        N = len(train_agents)
        positions = np.zeros(N, dtype=np.float32)
        velocities = np.zeros(N, dtype=np.float32)
        delays = np.zeros(N, dtype=np.float32)
        priorities = np.zeros(N, dtype=np.float32)

        for i, t in enumerate(train_agents):
            t_id = str(t.train_id)
            if t_id in self.telemetry_cache:
                rec = self.telemetry_cache[t_id]
                positions[i] = rec["distance_km"]
                velocities[i] = rec["speed_ms"]
                delays[i] = rec["delay_min"]
            else:
                positions[i] = t.current_distance_km
                velocities[i] = t.current_speed_kmh / 3.6
                delays[i] = t.total_delay_min

            priorities[i] = t.priority

        return {
            "positions": positions,
            "velocities": velocities,
            "delays": delays,
            "priorities": priorities,
            "num_trains": N
        }
