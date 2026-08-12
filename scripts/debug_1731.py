import sys, os
sys.path.append("src")
from simulation_engine import RailwaySimulationEngine

engine = RailwaySimulationEngine()
engine.jump_to_time(1045.0) # Jump to 17:25 (1045 min)
engine.is_running = True

print(f"Starting at clock: {engine.get_full_state()['clock_format']}")

# Step forward minute by minute from 17:25 to 17:40
for step in range(15):
    engine.step()
    state = engine.get_full_state()
    trains = state["trains"]
    active = [t for t in trains if t["status"] in ["RUNNING", "HELD_AT_SIGNAL", "HELD_IN_LOOP", "HELD_OHE", "HELD_REFUSAL"]]
    
    print(f"\nClock: {state['clock_format']} ({engine.current_time_min} min) | Active trains count: {len(active)}")
    for t in active[:5]:
        print(f"  Train #{t['train_id']} ({t['name'][:20]}): status={t['status']} speed={t['current_speed_kmh']}kmh dist={t['current_distance_km']}km held_reason={t['held_reason']}")
