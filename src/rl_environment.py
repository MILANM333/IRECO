"""
rl_environment.py
=================
Standalone Gymnasium-style Railway Reinforcement Learning Environment (RailwayRLEnvironment).
Fuses Numerical (delay_min), Physical (distance_km, speed_ms, gradients), and Logical (G&SR rules) data.
"""

import numpy as np
from telemetry_ingestor import TelemetryIngestor

class RailwayRLEnvironment:
    """
    Gymnasium-compatible Environment interface for Indian Railways Corridor Dispatching.
    """
    def __init__(self, simulation_engine):
        self.sim = simulation_engine
        self.telemetry = TelemetryIngestor(corridor_length_km=440.0)
        self.action_space_size = 5  # Actions: 0=PROCEED_MAIN, 1=HOLD_LOOP_ALJN, 2=HOLD_LOOP_TDL, 3=SPEED_ADVISORY, 4=PLATFORM_REASSIGN

    def get_observation(self):
        """
        Constructs the observation state vector S_t.
        """
        for t in self.sim.train_agents:
            self.telemetry.process_rtis_pulse(
                train_id=t.train_id,
                lat=getattr(t, 'lat', 27.88),
                lon=getattr(t, 'lon', 78.08),
                current_speed_kmh=t.current_speed_kmh,
                delay_min=t.total_delay_min,
                distance_km=t.current_distance_km
            )

        tensor = self.telemetry.build_state_tensor(self.sim.train_agents)
        
        # Flatten state vector
        obs = np.concatenate([
            tensor["positions"],
            tensor["velocities"],
            tensor["delays"],
            tensor["priorities"]
        ])
        return obs

    def compute_reward(self):
        """
        Multi-objective reward function R_t minimizing lateness weighted by precedence P_i.
        R_t = - sum( (delay_i / P_i) + energy_penalty )
        """
        reward = 0.0
        for t in self.sim.train_agents:
            if t.status != "FINISHED":
                p_weight = max(1.0, float(t.priority))
                # Weighted delay penalty (Vande Bharat P=12 vs Freight P=1)
                lateness_penalty = (t.total_delay_min / p_weight) * 2.5
                
                # Energy penalty for stops/holds
                energy_penalty = 10.0 if t.status.startswith("HELD") else 0.0
                
                reward -= (lateness_penalty + energy_penalty)

        return float(reward)

    def step(self, action_dict=None):
        """
        Advances environment by 1 simulation step.
        """
        self.sim.step()
        obs = self.get_observation()
        reward = self.compute_reward()
        done = (self.sim.current_time_min >= 1440.0)
        info = {
            "clock": self.sim.current_time_min,
            "finished_trains": self.sim.metrics.get("finished_trains", 0),
            "total_passenger_delay": self.sim.metrics.get("total_passenger_delay_min", 0.0)
        }
        return obs, reward, done, info

    def reset(self):
        """
        Resets environment to baseline 05:50 AM state.
        """
        self.sim.reset_simulation()
        return self.get_observation()
