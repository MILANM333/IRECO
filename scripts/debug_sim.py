import sys, os
sys.path.append("src")
from simulation_engine import RailwaySimulationEngine

engine = RailwaySimulationEngine()
print(f"Initial time: {engine.current_time_min} | Clock: {engine.get_full_state()['clock_format']}")

engine.is_running = True

# Run 30 steps (from 350 min / 05:50 to 380 min / 06:20)
for i in range(30):
    engine.step()

state = engine.get_full_state()
print(f"Time after 30 steps: {engine.current_time_min} | Clock: {state['clock_format']}")

trains = state["trains"]
running_trains = [t for t in trains if t["status"] == "RUNNING"]
print(f"Total trains: {len(trains)}")
print(f"Running trains at 06:20: {len(running_trains)}")

for t in trains[:10]:
    print(f"  Train {t['train_id']} ({t['name'][:25]}): sched={t['scheduled_entry_min']} ({int(t['scheduled_entry_min']//60):02d}:{int(t['scheduled_entry_min']%60):02d}) status={t['status']} dist={t['current_distance_km']} km lat={t['lat']} lon={t['lon']}")
